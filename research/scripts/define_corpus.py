"""Clones the benchmark corpus repositories and writes research/corpus.json."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

REPOS = [
    # Python
    "psf/black",
    "pallets/flask",
    "tiangolo/fastapi",
    "Textualize/rich",
    # JS/TS
    "expressjs/express",
    "facebook/react",
    "nestjs/nest",
    # Go
    "gin-gonic/gin",
    "spf13/cobra",
    "gohugoio/hugo",
    # Java
    "spring-projects/spring-petclinic",
    "google/guava",
    # C/C++
    "nlohmann/json",
    "redis/redis",
    # Rust
    "rust-lang/cargo",
    "tokio-rs/tokio",
    # Monorepo / Large
    "babel/babel",
    "angular/angular",
    # Minimal / Script-based
    "chalk/chalk",
    "pypa/pip",
    # Web App Examples
    "gothinkster/node-express-realworld-example-app",
    "gothinkster/golang-gin-realworld-example-app",
]


def _remove_git_dir(git_dir: Path) -> None:
    if not git_dir.exists():
        return
    try:
        shutil.rmtree(git_dir)
    except OSError:
        # Windows can mark git pack files read-only.
        for child in git_dir.rglob("*"):
            try:
                child.chmod(0o777)
            except OSError:  # noqa: PERF203 - best-effort chmod per file
                pass
        shutil.rmtree(git_dir, ignore_errors=True)


def main() -> None:
    corpus_dir = PROJECT_ROOT / "research" / "benchmark_corpus"
    corpus_dir.mkdir(parents=True, exist_ok=True)

    corpus_data = []
    print(f"Defining corpus of {len(REPOS)} repositories...")
    for repo in REPOS:
        repo_name = repo.split("/")[-1]
        target_dir = corpus_dir / repo_name

        if not target_dir.exists():
            print(f"Cloning {repo}...")
            subprocess.run(
                [
                    "git",
                    "clone",
                    "--depth",
                    "1",
                    f"https://github.com/{repo}.git",
                    str(target_dir),
                ],
                check=True,
            )

        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=target_dir,
            capture_output=True,
            text=True,
            check=True,
        )
        sha = result.stdout.strip()

        _remove_git_dir(target_dir / ".git")

        corpus_data.append(
            {
                "owner_name": repo,
                "local_path": target_dir.relative_to(PROJECT_ROOT).as_posix(),
                "sha": sha,
            }
        )
        print(f"Pinned {repo} at {sha}")

    (PROJECT_ROOT / "research" / "corpus.json").write_text(
        json.dumps(corpus_data, indent=2), encoding="utf-8"
    )
    print("Corpus defined and saved to research/corpus.json")


if __name__ == "__main__":
    main()
