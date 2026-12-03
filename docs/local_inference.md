# Local inference on Windows

The recorded hybrid and local experiments used one localhost llama.cpp server with sequential requests. The reference machine had an MSI Vanguard RTX 5080 (16 GB GDDR7), Ryzen 7 9800X3D, 32 GB DDR5-6000 and ASUS ROG Strix X870E-E Gaming WiFi. These are the reference specifications, not a tested minimum. A smaller compatible model may fit less GPU memory. Model changes affect proposals and observations.

Use the Windows CUDA 13.5 x64 binaries and accompanying CUDA runtime DLL archive from [llama.cpp build b12939](https://github.com/ggml-org/llama.cpp/releases/tag/b12939). Extract both into the same directory, including llama-server.exe and its DLLs. The recorded commit was 0df40737c. No executables or weights are stored here.

## Obtain the reference models

The pinned Unsloth files match the installed reference SHA-256 digests. The primary model is a dynamic Q3_K_XL quantization. The Q4_0 MTP draft was used for speculative decoding. The multimodal projection file was unused.

```powershell
$models = "D:\models"
New-Item -ItemType Directory -Force $models | Out-Null
$revision = "4af51b3542f775b0a8e4b310bfb3f17e01c306c9"
$base = "https://huggingface.co/unsloth/Qwen3.8-27B-GGUF/resolve/$revision"
curl.exe -fL --retry 2 "$base/Qwen3.8-27B-UD-Q3_K_XL.gguf" -o "$models/Qwen3.8-27B-UD-Q3_K_XL.gguf"
curl.exe -fL --retry 2 "$base/MTP/mtp-Qwen3.8-27B-Q4_0.gguf" -o "$models/mtp-Qwen3.8-27B-Q4_0.gguf"
Get-FileHash "$models/*.gguf" -Algorithm SHA256
```

| File | SHA-256 |
|---|---|
| Qwen3.8-27B-UD-Q3_K_XL.gguf | `7b20f0679da6f5c6ec7971e241630f44fe1e123e5c99bfea90c433268b355723` |
| mtp-Qwen3.8-27B-Q4_0.gguf | `50d9ce5a6da381bbcfb31061cf73df94a90e6faf8efeddee379a9cb8f1501c6e` |

[Model repository at the recorded distribution revision](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF/tree/4af51b3542f775b0a8e4b310bfb3f17e01c306c9)

## Launch the server and check its identity

Choose a key file outside the working tree. These commands generate a new local bearer if the file is absent. Restrict the file to your account. Adjust the two example installation directories.

```powershell
$llama = "C:\tools\llama"
$models = "D:\models"
$env:QWEN_KEY_FILE = Join-Path $env:LOCALAPPDATA "llama-local.key"
if (-not (Test-Path $env:QWEN_KEY_FILE)) {
    [IO.File]::WriteAllText($env:QWEN_KEY_FILE, [guid]::NewGuid().ToString("N") + [guid]::NewGuid().ToString("N"))
}
& "$llama\llama-server.exe" -m "$models\Qwen3.8-27B-UD-Q3_K_XL.gguf" -md "$models\mtp-Qwen3.8-27B-Q4_0.gguf" -ngl 99 -c 16384 -fa on -ctk q8_0 -ctv q8_0 -b 512 -ub 256 -np 1 --spec-type draft-mtp --spec-draft-n-max 4 --host 127.0.0.1 --port 8080 --api-key-file "$env:QWEN_KEY_FILE"
```

In the experiment shell:

```powershell
$env:QWEN_ENDPOINT = "http://127.0.0.1:8080/v1"
$env:QWEN_KEY_FILE = Join-Path $env:LOCALAPPDATA "llama-local.key"
$headers = @{ Authorization = "Bearer " + (Get-Content -Raw $env:QWEN_KEY_FILE).Trim() }
$served = (Invoke-RestMethod "$env:QWEN_ENDPOINT/models" -Headers $headers).data
$served | Select-Object id
$env:QWEN_MODEL = $served[0].id
```

The adapter uses the served identifier and validates it against the models endpoint. For alternatives, launch a compatible llama.cpp model, select its actual identifier, and size the server context to fit the circuit and history. The reference used 16,384 context tokens, temperature zero, disabled thinking, JSON-schema output, and caps of 1,024 planner / 256 worker output tokens. Set V2_LOCAL_PLANNER_TOKENS and V2_LOCAL_WORKER_TOKENS to override those output limits. Alternative local models have not been benchmarked here.
