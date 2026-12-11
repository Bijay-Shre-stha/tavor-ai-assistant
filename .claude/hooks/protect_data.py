"""PreToolUse hook: block any modification of the assignment's reference data.

Protected (read-only, never edited): documents/**, Guide.md, questions.json.
Reads are allowed. Exit code 2 blocks the tool call and shows stderr to Claude.
"""
import json
import re
import sys

PROTECTED = re.compile(r"(^|[\\/\s\"'=])(documents[\\/]|Guide\.md\b|questions\.json\b)", re.I)
# Shell operations that can change, move or delete a file.
# A redirect counts only when its target is a protected path (so 2>&1, > /dev/null are fine).
REDIRECT_TO_PROTECTED = re.compile(r">{1,2}\s*[\"']?[^\s;&|]*(documents[\\/]|Guide\.md|questions\.json)", re.I)
WRITES = re.compile(
    r"(\btee\b|\brm\b|\bmv\b|\bcp\b|\bsed\s+-i|\bperl\s+-i|\btruncate\b|\bdd\b|\bchmod\b|\battrib\b"
    r"|\bgit\s+(checkout|restore|rm|mv|reset|clean|stash)\b|\bln\b|\binstall\b|\bunlink\b|\btouch\b"
    r"|Set-Content|Add-Content|Out-File|Remove-Item|Move-Item|Copy-Item|Rename-Item|Clear-Content|New-Item"
    r"|\.write_text|\.write_bytes|open\([^)]*['\"][wa+])",
    re.I,
)


def blocked(tool, inp):
    if tool in ("Write", "Edit", "NotebookEdit", "MultiEdit"):
        path = inp.get("file_path") or inp.get("notebook_path") or ""
        return bool(PROTECTED.search(" " + path.replace("\\", "/")))
    if tool in ("Bash", "PowerShell"):
        cmd = inp.get("command", "")
        return bool(REDIRECT_TO_PROTECTED.search(cmd) or (PROTECTED.search(cmd) and WRITES.search(cmd)))
    return False


def main():
    data = json.load(sys.stdin)
    if blocked(data.get("tool_name", ""), data.get("tool_input", {})):
        print("Blocked: documents/, Guide.md and questions.json are read-only reference data "
              "for this project and must never be modified, moved or deleted.", file=sys.stderr)
        sys.exit(2)


def _selftest():
    assert blocked("Edit", {"file_path": r"D:\x\tavor-ai-assistant\documents\en_02_shipping_policy.md"})
    assert blocked("Write", {"file_path": "/repo/Guide.md"})
    assert not blocked("Edit", {"file_path": "/repo/docs/architecture.md"})
    assert blocked("Bash", {"command": "sed -i 's/a/b/' documents/en_01_company_overview.md"})
    assert blocked("Bash", {"command": "echo x > questions.json"})
    assert blocked("Bash", {"command": "rm -rf documents/"})
    assert blocked("PowerShell", {"command": "Set-Content Guide.md 'x'"})
    assert not blocked("Bash", {"command": "cat documents/en_01_company_overview.md"})
    assert not blocked("Bash", {"command": "grep -n Summit documents/*.md"})
    assert not blocked("Bash", {"command": "python .claude/skills/rag-check/check.py"})
    assert not blocked("Bash", {"command": "git hash-object documents/a.md; git push 2>&1 | tail -2"})
    assert not blocked("Bash", {"command": "printf 'documents/** -text' > .gitattributes"})
    assert blocked("Bash", {"command": "cat x >> documents/en_01.md"})
    assert blocked("Bash", {"command": "echo x 2>&1 > Guide.md"})
    print("selftest ok")


if __name__ == "__main__":
    _selftest() if "--selftest" in sys.argv else main()
