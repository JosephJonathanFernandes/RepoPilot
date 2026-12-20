from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from repopilot.architecture import detect_architecture
from repopilot.entrypoints import detect_entrypoints
from repopilot.facts import extract_facts
from repopilot.models import RunInstructions
from repopilot.scanner import scan_repository
from repopilot.workspaces import detect_workspaces


class TestWorkspaces(unittest.TestCase):
    def setUp(self) -> None:
        self.test_dir = tempfile.mkdtemp()
        self.root = Path(self.test_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.test_dir)

    def _write(self, relative_path: str, content: str) -> None:
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def _workspaces(self):
        return detect_workspaces(scan_repository(str(self.root)))

    def test_npm_list_workspaces(self) -> None:
        self._write(
            "package.json",
            json.dumps({"name": "root", "workspaces": ["apps/*", "packages/*"]}),
        )
        self._write("yarn.lock", "")
        self._write("apps/web/package.json", json.dumps({"name": "web", "version": "1.0.0"}))
        self._write(
            "packages/ui/package.json",
            json.dumps({"name": "ui", "version": "2.0.0", "description": "UI kit"}),
        )

        workspaces = self._workspaces()

        self.assertEqual(len(workspaces), 1)
        workspace = workspaces[0]
        self.assertEqual(workspace.declaration, "package.json")
        self.assertEqual(workspace.ecosystem, "yarn")
        self.assertEqual(workspace.patterns, ["apps/*", "packages/*"])
        self.assertEqual([pkg.path for pkg in workspace.packages], ["apps/web", "packages/ui"])
        by_path = {pkg.path: pkg for pkg in workspace.packages}
        self.assertEqual(by_path["apps/web"].name, "web")
        self.assertEqual(by_path["apps/web"].manifest, "apps/web/package.json")
        self.assertEqual(by_path["packages/ui"].version, "2.0.0")
        self.assertEqual(by_path["packages/ui"].description, "UI kit")

    def test_npm_object_workspaces_and_exclusion(self) -> None:
        self._write(
            "package.json",
            json.dumps(
                {
                    "name": "root",
                    "workspaces": {
                        "packages": ["apps/*", "!apps/legacy"],
                    },
                }
            ),
        )
        self._write("apps/api/package.json", json.dumps({"name": "api"}))
        self._write("apps/legacy/package.json", json.dumps({"name": "legacy"}))

        workspaces = self._workspaces()

        self.assertEqual(workspaces[0].ecosystem, "npm")
        self.assertEqual([pkg.path for pkg in workspaces[0].packages], ["apps/api"])

    def test_pnpm_workspace_takes_priority_and_supports_double_star(self) -> None:
        self._write(
            "package.json",
            json.dumps({"name": "root", "workspaces": ["ignored/*"]}),
        )
        self._write(
            "pnpm-workspace.yaml",
            "packages:\n"
            "  - 'apps/*'\n"
            '  - "packages/**"  # nested packages\n'
            "  - '!packages/legacy'\n"
            "catalog:\n"
            "  react: 18\n",
        )
        self._write("apps/web/package.json", json.dumps({"name": "web"}))
        self._write("packages/ui/package.json", json.dumps({"name": "ui"}))
        self._write("packages/nested/deep/package.json", json.dumps({"name": "deep"}))
        self._write("packages/legacy/package.json", json.dumps({"name": "legacy"}))
        self._write("ignored/foo/package.json", json.dumps({"name": "ignored"}))

        workspaces = self._workspaces()

        self.assertEqual(workspaces[0].declaration, "pnpm-workspace.yaml")
        self.assertEqual(workspaces[0].ecosystem, "pnpm")
        self.assertEqual(
            [pkg.path for pkg in workspaces[0].packages],
            ["apps/web", "packages/nested/deep", "packages/ui"],
        )

    def test_pnpm_inline_flow_list(self) -> None:
        self._write("pnpm-workspace.yaml", 'packages: ["packages/*"]\n')
        self._write("packages/a/package.json", json.dumps({"name": "a"}))

        workspaces = self._workspaces()

        self.assertEqual([pkg.path for pkg in workspaces[0].packages], ["packages/a"])

    def test_lerna_workspace(self) -> None:
        self._write("lerna.json", json.dumps({"packages": ["modules/*"]}))
        self._write("modules/core/package.json", json.dumps({"name": "core"}))

        workspaces = self._workspaces()

        self.assertEqual(workspaces[0].declaration, "lerna.json")
        self.assertEqual(workspaces[0].ecosystem, "lerna")
        self.assertEqual([pkg.name for pkg in workspaces[0].packages], ["core"])

    def test_cargo_workspace_members_excludes_and_inherited_fields(self) -> None:
        self._write(
            "Cargo.toml",
            "[workspace]\n"
            'members = ["crates/*"]\n'
            'exclude = ["crates/ignored"]\n'
            "\n[workspace.package]\n"
            'version = "1.5.0"\n'
            'description = "Shared description"\n',
        )
        self._write(
            "crates/alpha/Cargo.toml",
            '[package]\nname = "alpha"\nversion.workspace = true\ndescription.workspace = true\n',
        )
        self._write(
            "crates/beta/Cargo.toml",
            '[package]\nname = "beta"\nversion = "2.0.0"\n',
        )
        self._write("crates/ignored/Cargo.toml", '[package]\nname = "ignored"\n')

        workspaces = self._workspaces()

        self.assertEqual(len(workspaces), 1)
        workspace = workspaces[0]
        self.assertEqual(workspace.declaration, "Cargo.toml")
        self.assertEqual(workspace.ecosystem, "cargo")
        self.assertEqual([pkg.path for pkg in workspace.packages], ["crates/alpha", "crates/beta"])
        alpha = workspace.packages[0]
        self.assertEqual(alpha.name, "alpha")
        self.assertEqual(alpha.version, "1.5.0")
        self.assertEqual(alpha.description, "Shared description")
        self.assertEqual(alpha.manifest, "crates/alpha/Cargo.toml")
        beta = workspace.packages[1]
        self.assertEqual(beta.version, "2.0.0")
        self.assertEqual(beta.description, "")

    def test_go_work_block_and_single_use(self) -> None:
        self._write(
            "go.work",
            "go 1.22\n\nuse (\n    ./svc-a\n    ./libs/b\n)\n",
        )
        self._write("svc-a/go.mod", "module example.com/acme/svc-a\n\ngo 1.22\n")
        self._write("libs/b/go.mod", "module example.com/acme/b/v2\n\ngo 1.22\n")

        workspaces = self._workspaces()

        self.assertEqual(len(workspaces), 1)
        workspace = workspaces[0]
        self.assertEqual(workspace.declaration, "go.work")
        self.assertEqual(workspace.ecosystem, "go")
        self.assertEqual(
            [(pkg.path, pkg.name) for pkg in workspace.packages],
            [("svc-a", "svc-a"), ("libs/b", "b")],
        )
        self.assertEqual(workspace.packages[0].manifest, "svc-a/go.mod")

    def test_go_work_single_use_and_missing_go_mod(self) -> None:
        self._write("go.work", "go 1.22\nuse ./tool\nuse ./missing\n")
        self._write("tool/go.mod", "module example.com/acme/tool\n")

        workspaces = self._workspaces()

        self.assertEqual([pkg.path for pkg in workspaces[0].packages], ["tool"])

    def test_maven_modules_avoid_parent_field_leakage(self) -> None:
        self._write(
            "pom.xml",
            "<project>\n"
            "  <modelVersion>4.0.0</modelVersion>\n"
            "  <parent><groupId>com.acme</groupId><artifactId>parent</artifactId>"
            "<version>9.9.9</version></parent>\n"
            "  <artifactId>root</artifactId>\n"
            "  <modules><module>service</module></modules>\n"
            "</project>\n",
        )
        self._write(
            "service/pom.xml",
            "<project>\n"
            "  <parent><groupId>com.acme</groupId><artifactId>parent-leak</artifactId>"
            "<version>9.9.9</version></parent>\n"
            "  <artifactId>service-a</artifactId>\n"
            "  <version>1.2.3</version>\n"
            "  <description>Service A</description>\n"
            "  <dependencies><dependency><artifactId>dep-only</artifactId></dependency></dependencies>\n"
            "</project>\n",
        )

        workspaces = self._workspaces()

        self.assertEqual(workspaces[0].declaration, "pom.xml")
        self.assertEqual(workspaces[0].ecosystem, "maven")
        package = workspaces[0].packages[0]
        self.assertEqual(package.path, "service")
        self.assertEqual(package.name, "service-a")
        self.assertEqual(package.version, "1.2.3")
        self.assertEqual(package.description, "Service A")
        self.assertEqual(package.manifest, "service/pom.xml")

    def test_uv_workspace_members_and_excludes(self) -> None:
        self._write(
            "pyproject.toml",
            "[project]\n"
            'name = "root"\n'
            "\n[tool.uv.workspace]\n"
            'members = ["packages/*"]\n'
            'exclude = ["packages/skip"]\n',
        )
        self._write(
            "packages/core/pyproject.toml",
            '[project]\nname = "core"\nversion = "0.3.0"\ndescription = "Core lib"\n',
        )
        self._write(
            "packages/cfg/setup.cfg",
            "[metadata]\nname = cfg-pkg\nversion = 0.1.0\n",
        )
        self._write(
            "packages/skip/pyproject.toml",
            '[project]\nname = "skip"\n',
        )

        workspaces = self._workspaces()

        self.assertEqual(workspaces[0].declaration, "pyproject.toml")
        self.assertEqual(workspaces[0].ecosystem, "uv")
        by_path = {pkg.path: pkg for pkg in workspaces[0].packages}
        self.assertEqual(sorted(by_path), ["packages/cfg", "packages/core"])
        self.assertEqual(by_path["packages/core"].name, "core")
        self.assertEqual(by_path["packages/core"].version, "0.3.0")
        self.assertEqual(by_path["packages/core"].description, "Core lib")
        self.assertEqual(by_path["packages/cfg"].manifest, "packages/cfg/setup.cfg")
        self.assertEqual(by_path["packages/cfg"].name, "cfg-pkg")

    def test_declared_workspace_without_matching_packages_is_preserved(self) -> None:
        self._write("package.json", json.dumps({"workspaces": ["packages/*"]}))

        workspaces = self._workspaces()

        self.assertEqual(len(workspaces), 1)
        self.assertEqual(workspaces[0].packages, [])

    def test_malformed_manifests_are_ignored(self) -> None:
        self._write("package.json", "{not valid json")
        self._write("pnpm-workspace.yaml", "packages:\n  - [broken\n")
        self._write("Cargo.toml", "[workspace\nmembers = [")
        self._write("go.work", "go 1.22\n")
        self._write("pom.xml", "<project><artifactId>root</artifactId></project>")
        self._write("pyproject.toml", "[project\nname = 'broken'")

        self.assertEqual(self._workspaces(), [])

    def test_repository_without_workspace_declarations(self) -> None:
        self._write("app.py", "print('hi')\n")
        self._write("package.json", json.dumps({"name": "single", "version": "1.0.0"}))

        self.assertEqual(self._workspaces(), [])

    def test_workspace_declaration_marks_monorepo_architecture(self) -> None:
        self._write("Cargo.toml", '[workspace]\nmembers = ["crates/*"]\n')
        for name in ("alpha", "beta"):
            self._write(
                f"crates/{name}/Cargo.toml",
                f'[package]\nname = "{name}"\nversion = "0.1.0"\n',
            )
            self._write(f"crates/{name}/src/lib.rs", "pub fn f() {}\n")

        inventory = scan_repository(str(self.root))
        facts = extract_facts(inventory)
        workspaces = detect_workspaces(inventory)
        entrypoints = detect_entrypoints(inventory, facts)
        architecture = detect_architecture(
            inventory,
            facts,
            entrypoints,
            RunInstructions(install=[], build=[], run=[], test=[]),
            workspaces=workspaces,
        )

        monorepo = next(p for p in architecture.patterns if p.name == "MONOREPO")
        self.assertIn("Declares 2 workspace packages via Cargo.toml", monorepo.evidence)
        # Workspace declarations add MONOREPO without overriding more specific patterns.
        self.assertEqual(architecture.patterns[-1].name, "MONOREPO")


if __name__ == "__main__":
    unittest.main()
