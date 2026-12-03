"""Schema-validated providers. Only the local endpoint receives its bearer token."""
import json
import os
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from http.client import HTTPException

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from .spice import ROOT

ROLES = json.loads((ROOT/"prompts/roles.json").read_text())


class Note(BaseModel):
    model_config = ConfigDict(extra="forbid")
    observation: str = Field(min_length=1, max_length=600)


class Choice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    candidate_id: int
    rationale: str = Field(min_length=1, max_length=600)


class Provider:
    def __init__(self, kind, folder):
        self.kind, self.folder = kind, folder
        self.model = "deterministic"
        self.schema_mode = True
        self.timeout = 75
        if kind == "local":
            self.url = os.getenv("QWEN_ENDPOINT", "http://127.0.0.1:8080/v1").rstrip("/")
            if urlsplit(self.url).hostname not in ("localhost", "127.0.0.1", "::1"):
                raise ValueError("Local credentials require a loopback endpoint")
            token = os.getenv("QWEN_API_KEY", "")
            if not token and os.getenv("QWEN_KEY_FILE"):
                token = Path(os.environ["QWEN_KEY_FILE"]).read_text().strip()
            self.headers = {"Authorization": "Bearer " + token} if token else {}
            entries = self.http("/models")["data"]
            requested = os.getenv("QWEN_MODEL")
            if len(entries) != 1 and not requested:
                raise ValueError("Select one served QWEN_MODEL")
            self.model = requested or entries[0]["id"]
            entry = next((x for x in entries if x["id"] == self.model),None)
            if not entry:
                raise ValueError("Requested Qwen model is unavailable")
            (folder/"local-server.json").write_text(json.dumps(entry,indent=2))
        elif kind == "claude":
            self.url = os.getenv("ANTHROPIC_ENDPOINT", "https://api.anthropic.com/v1").rstrip("/")
            if urlsplit(self.url).scheme != "https":
                raise ValueError("Claude requires HTTPS")
            self.headers = {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"}
            self.model = os.environ["ANTHROPIC_MODEL"]

    def http(self, route, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = Request(self.url+route, data, {**self.headers, "Content-Type":"application/json"})
        with urlopen(req, timeout=self.timeout) as response:
            return json.load(response)

    def ask(self, role, context, schema):
        if self.kind == "mock":
            if schema is Choice:
                return Choice(candidate_id=context["menu"][0]["id"], rationale="Deterministic software test")
            return Note(observation="Deterministic software test")
        system = ROLES[role]+" Return only JSON matching "+json.dumps(schema.model_json_schema())
        messages = [{"role":"user", "content":json.dumps(context,allow_nan=False)}]
        last = ""
        for attempt in range(3):
            usage = {}
            started = time.monotonic()
            error = None
            try:
                if self.kind == "local":
                    body = dict(model=self.model, messages=[{"role":"system","content":system}]+messages,
                        max_tokens=256, temperature=0, chat_template_kwargs={"enable_thinking":False})
                    if self.schema_mode:
                        body["response_format"] = {"type":"json_schema","json_schema":{"name":role,"schema":schema.model_json_schema()}}
                    response = self.http("/chat/completions",body)
                    usage = response.get("usage",{})
                    raw = response["choices"][0]["message"]["content"]
                else:
                    json_schema = schema.model_json_schema()

                    for prop in json_schema.get("properties", {}).values():
                        prop.pop("minLength", None)
                        prop.pop("maxLength", None)

                    response = self.http("/messages", dict(
                        model=self.model,
                        max_tokens=4096,
                        system=system,
                        messages=messages,
                        output_config={
                            "effort": "medium",
                            "format": {
                                "type": "json_schema",
                                "schema": json_schema
                            }
                        }
                    ))
                    usage = response.get("usage",{})
                    raw = "".join(x["text"] for x in response["content"] if x["type"]=="text")
                result = schema.model_validate_json(raw)
                if schema is Choice and result.candidate_id not in [x["id"] for x in context["menu"]]:
                    raise ValueError("ID outside the offered menu")
                return result
            except (HTTPError, URLError, OSError, HTTPException, ValueError, ValidationError, KeyError, TypeError, IndexError) as e:
                error = f"{type(e).__name__}: {str(e)[:200]}"
                last = error
                if isinstance(e,HTTPError) and e.code in (401,403):
                    raise RuntimeError(f"{self.kind} authentication failed") from None
                if isinstance(e,HTTPError) and e.code in (400,422) and self.kind=="local" and self.schema_mode:
                    self.schema_mode=False
                messages = messages[:1]+[{"role":"user","content":"Retry with a valid JSON object and an offered ID if applicable."}]
            finally:
                with (self.folder/"provider.jsonl").open("a",encoding="utf-8") as f:
                    f.write(json.dumps(dict(role=role,provider=self.kind,model=self.model,attempt=attempt+1,
                        elapsed_s=time.monotonic()-started,usage=usage,error=error,schema_mode=self.schema_mode))+"\n")
        raise RuntimeError(f"{self.kind} failed after three requests: {last}")
