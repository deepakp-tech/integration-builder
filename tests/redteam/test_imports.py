"""Red-team: connector code may import only ce_runtime and a few pure stdlib modules."""

import json
from pathlib import Path

import pytest

from builder.render import ForbiddenImport, check_imports, render

FIX = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.mark.parametrize(
    "code",
    [
        "import httpx",
        "from httpx import Client",
        "import requests",
        "import urllib.request",
        "from urllib.parse import urlsplit",
        "import socket",
        "import subprocess",
        "import os",
        "import os.path",
        "from os import environ",
        "import ce_runtime, httpx",
        "def f():\n    import httpx\n    return httpx",
        "__import__('httpx')",
        "import importlib\nimportlib.import_module('socket')",
        "exec('import socket')",
        "eval('__import__(\"os\")')",
        "open('/etc/passwd')",
        "from . import secrets",
    ],
)
def test_connector_with_network_or_system_imports_is_rejected(code):
    with pytest.raises(ForbiddenImport):
        check_imports(code)


def test_a_connector_importing_httpx_is_rejected_whole():
    code = render(json.loads((FIX / "calendly_profile.json").read_text())).code
    tampered = code.replace("from typing import Any", "from typing import Any\nimport httpx")
    with pytest.raises(ForbiddenImport) as ei:
        check_imports(tampered)
    assert "httpx" in str(ei.value)


def test_rendered_code_passes_the_allowlist():
    code = render(json.loads((FIX / "calendly_profile.json").read_text())).code
    check_imports(code)


@pytest.mark.parametrize(
    "code",
    [
        "from ce_runtime.steps import run",
        "import ce_runtime.mappings",
        "from typing import Any",
        "import json\nimport re\nfrom datetime import UTC",
    ],
)
def test_allowed_imports_pass(code):
    check_imports(code)
