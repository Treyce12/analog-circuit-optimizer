"""Coordinated proposals and durable prepaid-request reservations for hybrid mode."""
import os
import json
import math
from pathlib import Path
from pydantic import BaseModel, ConfigDict, Field
from ..providers import Note, Provider
from .circuit import BASE, CFG, ROOT, validate

PROMPTS=json.loads((ROOT/"prompts/v2.json").read_text())

class Change(BaseModel):
    model_config=ConfigDict(extra="forbid")
    name:str
    value:str

class Proposal(BaseModel):
    model_config=ConfigDict(extra="forbid")
    seed_id:int
    changes:list[Change]=Field(max_length=12)
    rationale:str=Field(min_length=1,max_length=220)


def apply_changes(anchor, proposal):
    p=anchor.copy()
    seen=set()
    for edit in proposal.changes:
        if edit.name in seen or edit.name not in CFG["choices"]:
            raise ValueError("Unknown or repeated parameter")
        seen.add(edit.name)
        if edit.name=="parallel" and edit.value.isdecimal():
            p[edit.name]=int(edit.value)
            continue
        options=CFG["choices"][edit.name]
        p[edit.name]=next((v for v in options if str(v)==edit.value or (isinstance(v,(int,float)) and str(float(v))==edit.value)),None)
    return validate(p)


def read_lines(path):
    return [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def append(path, item):
    with path.open("a",encoding="utf-8") as stream:
        stream.write(json.dumps(item,allow_nan=False)+"\n")


class SpendingLimit(RuntimeError):
    pass


class Agents:
    def __init__(self, folder, mode, ceiling):
        self.mode,self.folder,self.ceiling=mode,folder,ceiling
        self.worker=Provider({"mock":"mock","api-only":"claude"}.get(mode,"local"),folder)
        self.planner=Provider("claude",folder) if mode=="hybrid" else self.worker
        if mode in ("api-only","hybrid") and self.planner.model!=CFG["pricing"]["model"]:
            raise ValueError("Model differs from the configured pricing profile")

    def request(self, role, context, schema):
        provider=self.planner if role=="planner" else self.worker
        if self.mode=="mock":
            return Note(observation="Deterministic bench and verifier; no model inference.")
        # Use role-specific V2 system instructions plus the schema. Never modify V1 prompts.
        system=PROMPTS[role]
        if role=="planner":
            system+=" For a suggested design return its numeric seed_id with an empty changes list. For a custom proposal use seed_id=-1 and coordinated edits relative to incumbent. Give a single short rationale under 180 characters. Emit JSON immediately."
        structured=schema.model_json_schema()
        messages=[{"role":"user","content":json.dumps(context,allow_nan=False)}]
        if provider.kind=="local":
            body=dict(model=provider.model,messages=[{"role":"system","content":system}]+messages,
                temperature=0,max_tokens=int(os.getenv("V2_LOCAL_PLANNER_TOKENS",1024) if role=="planner" else os.getenv("V2_LOCAL_WORKER_TOKENS",256)),chat_template_kwargs={"enable_thinking":False},
                response_format={"type":"json_schema","json_schema":{"name":role,"schema":structured}})
            route="/chat/completions"
        else:
            # Validate string/list bounds locally. Claude supports a subset of JSON Schema.
            for prop in structured.get("properties",{}).values():
                for bound in ("maxLength","minLength","maxItems"):
                    prop.pop(bound,None)
            limit=int(os.getenv("V2_CLOUD_OUTPUT_TOKENS",4096))
            if not 1<=limit<=4096: raise ValueError("Cloud output cap must be 1-4096 tokens")
            body=dict(model=provider.model,max_tokens=limit,system=system,messages=messages,
                output_config={"effort":"medium","format":{"type":"json_schema","schema":structured}})
            route="/messages"
        last=""
        for attempt in range(2):
            reserve=0.
            ledger=self.folder/"usage.jsonl"
            prices=CFG["pricing"]
            if provider.kind=="claude":
                # Byte upper bound plus API formatting allowance, standard uncached request.
                maximum_input=len(json.dumps(body).encode())+2048
                reserve=(maximum_input*prices["input_usd_mtok"]+body["max_tokens"]*prices["output_usd_mtok"])/1e6
                spent=sum(e["change_usd"] for e in read_lines(ledger))
                if not math.isfinite(self.ceiling) or spent+reserve>self.ceiling:
                    raise SpendingLimit("Insufficient remaining estimated budget for one bounded request")
            append(ledger,dict(event="reserve",provider=provider.kind,role=role,attempt=attempt+1,change_usd=reserve))
            usage={}
            error=None
            try:
                res=provider.http(route,body)
                usage=res.get("usage",{})
                raw=res["choices"][0]["message"]["content"] if provider.kind=="local" else "".join(b["text"] for b in res["content"] if b["type"]=="text")
                return schema.model_validate_json(raw)
            except Exception as exc:
                last=type(exc).__name__
                error=last
                if getattr(exc,"code",0) in (401,403): break
            finally:
                known="input_tokens" in usage and "output_tokens" in usage
                charge=(usage["input_tokens"]*prices["input_usd_mtok"]+usage["output_tokens"]*prices["output_usd_mtok"])/1e6 if known else reserve
                append(ledger,dict(event="finish",provider=provider.kind,role=role,usage=usage,
                    error=error,estimated_usd=charge,change_usd=charge-reserve))
        raise RuntimeError(f"{role} provider request failed: {last}")


def score(r):
    c=r["checks"]
    return (c["component_thermal"]=="fail",not c["electrically_feasible"],sum(c["deficit"].values()),r["metrics"]["internal_w"])


def frontier(rows):
    valid=[r for r in rows if "metrics" in r and r["stage"]!="final"]
    def axes(r):
        return (int(r["checks"]["component_thermal"]=="fail"),sum(r["checks"]["deficit"].values()),r["metrics"]["internal_w"])
    return [r for r in valid if not any(all(a<=b for a,b in zip(axes(s),axes(r))) and axes(s)!=axes(r) for s in valid)]


def compact(r):
    m=r.get("metrics",{})
    keys=("gain_vv","bandwidth_hz","closed_bandwidth_hz","rin_ohm","thd_percent","swing_v","internal_w","supply_w","phase_margin_deg","gain_margin_db","nodes")
    return dict(call=r["call"],p=r["p"],metrics={k:m.get(k) for k in keys},verdict=r.get("checks"),error=r.get("error"),critic=r.get("critic"))
