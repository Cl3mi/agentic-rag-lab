import os
import subprocess

from scripts.check_publishable import scan

EMAIL = "claude3" + "@mci.edu"  # split so this file does not flag itself


def git(repo, *a):
    subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True,
                   env={"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                        "GIT_COMMITTER_EMAIL": "t@t", "PATH": os.environ["PATH"], "HOME": str(repo)})


def make_repo(tmp_path):
    git(tmp_path, "init", "-q")
    return tmp_path


def test_finds_token_in_working_tree(tmp_path):
    r = make_repo(tmp_path)
    (r / "a.txt").write_text("x = 'ghp_" + "a" * 36 + "'\n")
    git(r, "add", "."); git(r, "commit", "-qm", "c")
    assert any(f.kind == "github-token" for f in scan(r))


def test_finds_token_only_in_history(tmp_path):
    r = make_repo(tmp_path)
    (r / "a.txt").write_text("hf_" + "b" * 34 + "\n")
    git(r, "add", "."); git(r, "commit", "-qm", "c1")
    (r / "a.txt").write_text("clean\n")
    git(r, "commit", "-qam", "c2")
    found = scan(r)
    assert any(f.kind == "hf-token" and f.where.startswith("history") for f in found)
    assert not any(f.where.startswith("tree") for f in found)


def test_clean_repo_and_demo_passwords_ok(tmp_path):
    r = make_repo(tmp_path)
    (r / "example.env").write_text("MM_ADMIN_PASSWORD=Admin-Passw0rd!\nTAVILY_API_KEY=\n")
    git(r, "add", "."); git(r, "commit", "-qm", "c")
    assert scan(r) == []


def test_tracked_dotenv_flagged(tmp_path):
    r = make_repo(tmp_path)
    (r / ".env").write_text("A=1\n")
    git(r, "add", "-f", ".env"); git(r, "commit", "-qm", "c")
    assert any(f.kind == "tracked-env" for f in scan(r))


def test_api_key_with_value_flagged_empty_not(tmp_path):
    r = make_repo(tmp_path)
    (r / "x.env").write_text("LANGSMITH_" + "API_KEY=abc123\nTAVILY_API_KEY=\n")
    git(r, "add", "."); git(r, "commit", "-qm", "c")
    kinds = [f.kind for f in scan(r)]
    assert kinds.count("api-key-value") >= 1
    assert all("TAVILY" not in f.detail for f in scan(r))


def test_email_flagged_but_not_in_license(tmp_path):
    r = make_repo(tmp_path)
    (r / "LICENSE").write_text("contact " + EMAIL + "\n")
    (r / "b.txt").write_text("mail " + EMAIL + "\n")
    git(r, "add", "."); git(r, "commit", "-qm", "c")
    where = [f.where for f in scan(r) if f.kind == "personal-email" and f.where.startswith("tree")]
    assert where == ["tree:b.txt:1"]


def test_large_file_flagged(tmp_path):
    r = make_repo(tmp_path)
    with open(r / "big.bin", "wb") as fh:
        fh.truncate(21 * 1024 * 1024)
    git(r, "add", "."); git(r, "commit", "-qm", "c")
    assert any(f.kind == "large-file" for f in scan(r))
