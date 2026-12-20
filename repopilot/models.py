"""Shared data models for RepoPilot."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class FileInfo:
    path: str
    extension: str
    is_source: bool = False
    is_test: bool = False
    is_config: bool = False
    is_important: bool = False
    line_count: int | None = None


@dataclass
class RepositoryInventory:
    root: str
    files: list[FileInfo]
    directories: list[str]
    file_statistics: dict[str, int]
    important_files: list[str]
    source_files: list[str]
    test_files: list[str]
    config_files: list[str]


@dataclass
class Dependency:
    name: str
    version: str


@dataclass
class RepositoryFacts:
    languages: dict[str, int]
    manifests: list[str]
    package_managers: list[str]
    frameworks: list[str]
    dependencies: list[Dependency]


@dataclass
class EntryPoint:
    path: str
    type: str
    confidence: str
    reason: str
    existence: str = "OBSERVED"


@dataclass
class RunInstruction:
    command: str
    purpose: str
    confidence: str
    source: str


@dataclass
class RunInstructions:
    install: list[RunInstruction]
    build: list[RunInstruction]
    run: list[RunInstruction]
    test: list[RunInstruction]


@dataclass
class DirectoryInfo:
    path: str
    file_count: int
    source_file_count: int
    purpose_hint: str


@dataclass
class Component:
    path: str
    category: str
    confidence: str
    evidence: str


@dataclass
class ModuleRelation:
    source: str
    target: str
    relation: str
    evidence: str


@dataclass
class ArchitecturePattern:
    name: str
    confidence: str
    evidence: list[str]


@dataclass
class Architecture:
    directories: list[DirectoryInfo]
    components: list[Component]
    relations: list[ModuleRelation]
    patterns: list[ArchitecturePattern]


@dataclass
class RepositoryEvidence:
    repository_name: str
    inventory: RepositoryInventory
    facts: RepositoryFacts
    entrypoints: list[EntryPoint]
    run_instructions: RunInstructions
    architecture: Architecture


@dataclass
class ExplanationResponse:
    overview: str
    architecture: str
    how_to_run: list[str]
    entry_points: list[str]
    important_files: list[str]
    dependencies: list[str]
    getting_started: str
    contribution_areas: list[str]
    caveats: list[str]
