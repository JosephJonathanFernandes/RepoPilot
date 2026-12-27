"""Synthetic validation scenarios with known-good expected outputs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class Scenario:
    name: str
    files: dict[str, str]
    expected: dict[str, Any]


def get_scenarios() -> list[Scenario]:
    return [
        Scenario(
            name="python_cli",
            files={
                "main.py": "import sys\nimport utils\n\nif __name__ == '__main__':\n    pass",
                "utils.py": "def helper(): pass",
                "requirements.txt": "click==8.1.3",
                "tests/test_main.py": "def test_main(): pass",
            },
            expected={
                "languages": {"required": ["Python"]},
                "entry_points": {"required": ["main.py"]},
                "important_files": {"required": ["requirements.txt"]},
                "architecture_patterns": {"required": ["CLI_SCRIPT"]},
                "run_instructions": {"required": ["python main.py"]},
            },
        ),
        Scenario(
            name="fastapi_app",
            files={
                "app/main.py": "from fastapi import FastAPI\nfrom app.routes import api\n\napp = FastAPI()",
                "app/routes/api.py": "def router(): pass",
                "app/services/user.py": "def get_user(): pass",
                "app/models/db.py": "class User: pass",
                "config.py": "DATABASE_URL=''",
                "requirements.txt": "fastapi==0.95.0\nuvicorn==0.21.1",
                "README.md": (
                    "# Setup\n\n```bash\npython -m venv venv\n"
                    "pip install -r requirements.txt\n```\n"
                    "# Usage\n```bash\n$ uvicorn app.main:app --reload\n"
                    "INFO:     Uvicorn running on http://127.0.0.1:8000\n```\n"
                    "# Testing\n```console\n$ pytest\n"
                    "===== 1 passed in 0.01s =====\n```"
                ),
            },
            expected={
                "languages": {"required": ["Python"]},
                "frameworks": {"required": ["FastAPI"]},
                "entry_points": {"required": ["app/main.py"]},
                "important_files": {"required": ["requirements.txt"]},
                "architecture_patterns": {"required": ["BACKEND_API"]},
                "run_instructions": {
                    "required": [
                        "pip install -r requirements.txt",
                        "uvicorn app.main:app --reload",
                        "pytest",
                    ]
                },
            },
        ),
        Scenario(
            name="node_app",
            files={
                "package.json": (
                    '{"name": "test", "main": "src/index.js", '
                    '"scripts": {"start": "node src/index.js", "test": "jest"}}'
                ),
                "package-lock.json": "{}",
                "src/index.js": ("const express = require('express');\nconst app = express();"),
                "src/services/auth.js": "module.exports = {};",
                "src/routes/api.js": "module.exports = {};",
                "test/app.test.js": "test('works', () => {});",
            },
            expected={
                "languages": {"required": ["JavaScript"]},
                "package_managers": {"required": ["npm"]},
                "manifests": {"required": ["package.json", "package-lock.json"]},
                "entry_points": {"required": ["src/index.js"]},
                "architecture_patterns": {"required": ["BACKEND_API"]},
                "run_instructions": {"required": ["npm start", "npm test", "npm install"]},
            },
        ),
        Scenario(
            name="react_app",
            files={
                "package.json": '{"dependencies": {"react": "^18.2.0"}}',
                "yarn.lock": "...",
                "src/main.tsx": (
                    "import React from 'react';\nimport { createRoot } from 'react-dom/client';"
                ),
                "src/App.tsx": "export default function App() {}",
                "src/components/Button.tsx": "export function Button() {}",
                "src/pages/Home.tsx": "export default function Home() {}",
                "src/hooks/useData.ts": "export function useData() {}",
            },
            expected={
                "languages": {"required": ["TypeScript"]},
                "frameworks": {"required": ["React"]},
                "package_managers": {"required": ["yarn"]},
                "manifests": {"required": ["package.json"]},
                "architecture_patterns": {"required": ["FRONTEND"]},
                "run_instructions": {"required": ["yarn install"]},
            },
        ),
        Scenario(
            name="go_app",
            files={
                "go.mod": "module github.com/foo/bar\n\ngo 1.20",
                "cmd/server/main.go": 'package main\n\nimport "fmt"\n\nfunc main() {}',
                "internal/auth/auth.go": "package auth",
                "pkg/utils/utils.go": "package utils",
            },
            expected={
                "languages": {"required": ["Go"]},
                "manifests": {"required": ["go.mod"]},
                "entry_points": {"required": ["cmd/server/main.go"]},
                "run_instructions": {"required": ["go run ./cmd/server"]},
            },
        ),
        Scenario(
            name="rust_cli",
            files={
                "Cargo.toml": '[package]\nname = "demo"\nversion = "0.1.0"\n',
                "src/main.rs": 'fn main() { println!("hi"); }',
            },
            expected={
                "languages": {"required": ["Rust"]},
                "frameworks": {"required": ["Rust/Cargo"]},
                "manifests": {"required": ["Cargo.toml"]},
                "package_managers": {"required": ["cargo"]},
                "entry_points": {"required": ["src/main.rs"]},
                "architecture_patterns": {"required": ["CLI_SCRIPT"]},
                "run_instructions": {"required": ["cargo build", "cargo run"]},
            },
        ),
        Scenario(
            name="python_library",
            files={
                "pyproject.toml": (
                    '[project]\nname = "sample-lib"\nversion = "0.1.0"\n'
                    'description = "A sample Python library"\nlicense = {text = "MIT"}\n'
                ),
                "src/sample_lib/__init__.py": "__all__ = ['core']\n",
                "src/sample_lib/core.py": "def run():\n    return 'ok'\n",
                "tests/test_core.py": "def test_run():\n    assert True\n",
                "README.md": "# Sample Library\n\n```bash\npip install .\n```\n",
            },
            expected={
                "languages": {"required": ["Python"]},
                "manifests": {"required": ["pyproject.toml"]},
                "entry_points": {"required": ["src/sample_lib/__init__.py"]},
                "important_files": {"required": ["pyproject.toml"]},
                "architecture_patterns": {"required": ["LIBRARY"]},
                "run_instructions": {"required": ["pip install ."]},
            },
        ),
        Scenario(
            name="rust_library",
            files={
                "Cargo.toml": (
                    '[package]\nname = "sample-core"\nversion = "0.2.0"\n'
                    'description = "Sample Rust library"\nlicense = "MIT"\n'
                ),
                "src/lib.rs": "pub fn compute() -> i32 {\n    42\n}\n",
                "tests/integration.rs": "#[test]\nfn works() {}\n",
            },
            expected={
                "languages": {"required": ["Rust"]},
                "manifests": {"required": ["Cargo.toml"]},
                "package_managers": {"required": ["cargo"]},
                "entry_points": {"required": ["src/lib.rs"]},
                "architecture_patterns": {"required": ["LIBRARY"]},
                "run_instructions": {"required": ["cargo build", "cargo test"]},
            },
        ),
        Scenario(
            name="go_library",
            files={
                "go.mod": "module github.com/example/widget\n\ngo 1.22\n",
                "widget.go": "package widget\n\ntype Widget struct{}\n",
                "widget_test.go": 'package widget\n\nimport "testing"\n\nfunc TestWidget(t *testing.T) {}\n',
                "internal/helper.go": "package internal\n\nfunc Help() {}\n",
            },
            expected={
                "languages": {"required": ["Go"]},
                "manifests": {"required": ["go.mod"]},
                "entry_points": {"required": ["widget.go"]},
                "architecture_patterns": {"required": ["LIBRARY"]},
                "run_instructions": {"required": ["go mod download", "go test ./..."]},
            },
        ),
        Scenario(
            name="cpp_library",
            files={
                "CMakeLists.txt": (
                    "cmake_minimum_required(VERSION 3.16)\n"
                    "project(SampleWidget VERSION 1.0.0)\n"
                    "add_library(sample_widget src/sample_widget.cpp)\n"
                ),
                "include/sample_widget.h": "#pragma once\nint widget_value();\n",
                "src/sample_widget.cpp": '#include "sample_widget.h"\n'
                "int widget_value() { return 7; }\n",
                "tests/test_widget.cpp": "int main() { return 0; }\n",
            },
            expected={
                "languages": {"required": ["C++", "C/C++"]},
                "manifests": {"required": ["CMakeLists.txt"]},
                "entry_points": {"required": ["include/sample_widget.h"]},
                "architecture_patterns": {"required": ["LIBRARY"]},
                "run_instructions": {"required": ["cmake --build build"]},
            },
        ),
        Scenario(
            name="monorepo",
            files={
                "package.json": '{"workspaces": ["apps/*", "packages/*"]}',
                "apps/web/package.json": '{"name": "web"}',
                "apps/api/package.json": '{"name": "api"}',
                "packages/ui/package.json": '{"name": "ui"}',
            },
            expected={
                "manifests": {
                    "required": [
                        "package.json",
                        "apps/web/package.json",
                        "apps/api/package.json",
                        "packages/ui/package.json",
                    ]
                },
                "architecture_patterns": {"required": ["MONOREPO"]},
                "workspaces": {"required": ["apps/api", "apps/web", "packages/ui"]},
            },
        ),
        Scenario(
            name="large_repo",
            files={
                "main.py": "if __name__ == '__main__': pass",
                ".git/config": "...",
                "node_modules/express/index.js": "...",
                ".venv/bin/python": "...",
            }
            | {f"src/file_{i}.py": "pass" for i in range(100)}
            | {f"node_modules/lib_{i}/index.js": "..." for i in range(200)},
            expected={
                "languages": {"required": ["Python"]},
                "entry_points": {"required": ["main.py"]},
                "run_instructions": {"required": ["python main.py"]},
            },
        ),
    ]
