# Third-party notices

Jobbot3000 is MIT licensed (see [LICENSE](LICENSE)). It uses the open-source packages below, which keep their own licenses. Versions are the ones tested on 2026-12-14; `engine/requirements.txt` sets the minimums. Each package's full license text ships with the package and is on its project page.

## Runtime packages (`engine/requirements.txt`)

| Package | License | Project |
| --- | --- | --- |
| FastAPI | MIT | https://github.com/fastapi/fastapi |
| Uvicorn | BSD-3-Clause | https://github.com/Kludex/uvicorn |
| python-multipart | Apache-2.0 | https://github.com/Kludex/python-multipart |
| pypdf | BSD-3-Clause | https://github.com/py-pdf/pypdf |
| python-docx | MIT | https://github.com/python-openxml/python-docx |
| fpdf2 | LGPL-3.0-only | https://github.com/py-pdf/fpdf2 |
| cryptography | Apache-2.0 OR BSD-3-Clause | https://github.com/pyca/cryptography |
| jsonschema | MIT | https://github.com/python-jsonschema/jsonschema |
| httpx | BSD-3-Clause | https://github.com/encode/httpx |

These packages bring their own dependencies (for example Starlette and Pydantic, both MIT), installed by pip with their licenses.

**fpdf2 (LGPL-3.0).** Jobbot3000 uses fpdf2 unmodified, as a separate package installed by pip, to make PDFs. It is not copied into this repository. Anyone may replace it with another version of fpdf2. Its source is at the project page above.

## Development and test tools

| Package | License | Project |
| --- | --- | --- |
| pytest | MIT | https://github.com/pytest-dev/pytest |
| Playwright for Python (`requirements-dev.txt`) | Apache-2.0 | https://github.com/microsoft/playwright-python |
| Ruff (CI lint) | MIT | https://github.com/astral-sh/ruff |

## The language model

Jobbot3000 does not include a model. It talks to a model server you run (LM Studio or Ollama). It is tested with **Meta Llama 3.1 8B Instruct**, which is licensed under the [Llama 3.1 Community License](https://github.com/meta-llama/llama-models/blob/main/models/llama3_1/LICENSE) and Meta's [Acceptable Use Policy](https://github.com/meta-llama/llama-models/blob/main/models/llama3_1/USE_POLICY.md). When a Llama model writes the drafts, that license asks a product built on it to show **"Built with Llama"**, which the app's footer and this README do. Llama 3.1 is licensed under the Llama 3.1 Community License, Copyright © Meta Platforms, Inc. All Rights Reserved.

If you load a different model, its own license applies instead.
