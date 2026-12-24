"""DDD dependency rule: domain <- application <- api; infrastructure implements ports."""

import ast
import re
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1] / "app"

FORBIDDEN = {
    "domain": ("application", "infrastructure", "api"),
    "application": ("infrastructure", "api"),
}
EXTERNAL = ("fastapi", "psycopg", "requests", "httpx", "pydantic_settings")
# Where the Postgres adapters may be wired to use cases. The request path has one root; the demo
# seed (RGB-7) is a script entry point that runs the real use cases offline, so it is the second
# and last one. The staging reset reuses the seed but wires no adapter, so it is not a root.
# Nothing else may be added without an explicit decision.
COMPOSITION_ROOTS = ("api/dependencies.py", "shared/seed_demo.py")
# Command line entry points allowed to import the seed: the seed itself and the staging reset.
SEED_ENTRY_POINTS = ("shared/seed_demo.py", "shared/reset_staging.py")


def _imports(path: Path) -> list[str]:
    names: list[str] = []
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return names


def _layer_files(layer: str) -> list[Path]:
    return [p for p in APP.rglob("*.py") if layer in p.relative_to(APP).parts[:-1]]


@pytest.mark.parametrize("layer", ["domain", "application"])
def test_layers_do_not_import_outward(layer):
    violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in _layer_files(layer)
        for name in _imports(p)
        if any(f".{bad}" in f".{name}." for bad in FORBIDDEN[layer])
    ]

    assert violations == []


def test_domain_does_not_import_external_libraries():
    violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in _layer_files("domain")
        for name in _imports(p)
        if name.split(".")[0] in EXTERNAL
    ]

    assert violations == []


def test_ai_packages_never_import_the_promotion_service():
    """No AI action changes a project's state (PRD rule)."""
    violations = [
        f"{p.relative_to(APP)} importa {name}"
        for pkg in ("ai", "report")
        for p in APP.rglob("*.py")
        if pkg in p.relative_to(APP).parts
        for name in _imports(p)
        if "lifecycle" in name or "briefing" in name
    ]

    assert violations == []


def test_only_the_composition_root_wires_the_project_plans_adapter():
    """RGB-16: the Postgres adapter of the plans is imported by `api/dependencies` alone (and
    the port lives in the domain, the use case in application)."""
    assert (APP / "opportunity/domain/ports.py").read_text().count("class ProjectPlans") == 1
    assert (APP / "opportunity/application/start_project.py").exists()
    violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        for name in _imports(p)
        if name.endswith("postgres_project_plans")
        and p.relative_to(APP).as_posix() not in COMPOSITION_ROOTS
    ]

    assert violations == []


def test_project_sheet_domain_is_pure_and_the_adapter_is_wired_by_the_composition_root_only():
    """RGB-17a: the sheet rules live in the domain without framework or driver imports; the
    port is in the domain, the use case in application, and the Postgres adapter is imported
    by `api/dependencies` alone."""
    sheet_domain = APP / "opportunity/domain/project_sheet.py"
    assert sheet_domain.exists()
    assert (APP / "opportunity/application/get_project_sheet.py").exists()
    assert (APP / "opportunity/domain/ports.py").read_text().count("class ProjectSheets") == 1
    forbidden = (*EXTERNAL, "backend.app.api", "psycopg")
    domain_violations = [
        name
        for name in _imports(sheet_domain)
        if name.split(".")[0] in EXTERNAL or any(name.startswith(bad) for bad in forbidden)
    ]
    wiring_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        for name in _imports(p)
        if name.endswith("postgres_project_sheets")
        and p.relative_to(APP).as_posix() not in COMPOSITION_ROOTS
    ]

    assert domain_violations == []
    assert wiring_violations == []


def test_the_slope_category_rule_lives_in_the_shared_kernel():
    """E5 · RGB-28: the technical data derive the slope type again when a person changes the
    slope, with the same rule as the terrain profile; neither context imports the other."""
    assert "backend.app.shared.domain.slope" in _imports(
        APP / "external_data" / "domain" / "terrain.py"
    )
    sheet_imports = _imports(APP / "technical_data" / "domain" / "technical_data.py")
    assert "backend.app.shared.domain.slope" in sheet_imports
    assert not [name for name in sheet_imports if "external_data" in name]


def test_the_sheet_reuses_the_cadastral_reference_rules_from_the_shared_kernel():
    """RGB-18 review: the reference format is shared, so the opportunity domain imports the
    shared kernel instead of reaching into another bounded context (external_data)."""
    shared = APP / "shared" / "domain" / "cadastral_reference.py"
    assert shared.exists()
    # The external_data name stays as the public entry point of that context (a re-export).
    assert "backend.app.shared.domain.cadastral_reference" in _imports(
        APP / "external_data" / "domain" / "cadastral_reference.py"
    )
    sheet_imports = _imports(APP / "opportunity" / "domain" / "project_sheet.py")
    assert "backend.app.shared.domain.cadastral_reference" in sheet_imports
    assert not [name for name in sheet_imports if "external_data" in name]


def test_the_sheet_promotion_depends_on_the_lifecycle_only_through_its_service():
    """RGB-19: only the promotion service changes a project's phase; the sheet use cases never
    write the phase themselves (no lifecycle repository, no infrastructure)."""
    path = APP / "opportunity" / "application" / "promote_project_sheet.py"
    imports = _imports(path)

    assert "backend.app.lifecycle.application.promotion_service" in imports
    assert not [name for name in imports if "lifecycle.infrastructure" in name]
    assert not [name for name in imports if "lifecycle.domain.ports" in name]


def test_the_portfolio_reuses_the_lifecycle_activation_rule():
    """RGB-8 review: «active» is one rule, owned by the lifecycle and reused by the portfolio."""
    lifecycle = APP / "lifecycle" / "domain" / "project.py"
    portfolio = APP / "portfolio" / "domain" / "project.py"
    tree = ast.parse(portfolio.read_text())

    assert "def activation_gaps(" in lifecycle.read_text()
    assert "backend.app.lifecycle.domain.project" in _imports(portfolio)

    is_active = next(
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "is_active"
    )
    statements = [
        node
        for node in is_active.body
        if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))
    ]
    assert len(statements) == 1, "is_active must only delegate"
    returned = statements[0]
    assert isinstance(returned, ast.Return)
    delegated = returned.value
    assert isinstance(delegated, ast.UnaryOp) and isinstance(delegated.op, ast.Not)
    assert isinstance(delegated.operand, ast.Call)
    assert isinstance(delegated.operand.func, ast.Name)
    assert delegated.operand.func.id == "activation_gaps"


def test_opportunity_and_briefing_do_not_read_the_pause_flag():
    """RGB-9 review: the rule "a paused project cannot be promoted" lives only in
    `lifecycle` (`PromotionService.check_promotable`). The `opportunity` and
    `briefing` contexts do not read `paused`, neither in their DTOs nor in their
    read adapters.

    `postgres_opportunity.add` initialises the `paused` column when creating the
    project; that is a lifecycle write, not a read to decide the promotion, so it
    is out of scope.
    """
    for context in ("opportunity", "briefing"):
        for path in sorted((APP / context).rglob("*.py")):
            tree = ast.parse(path.read_text())
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and node.attr == "paused":
                    raise AssertionError(
                        f"{path.relative_to(APP)}:{node.lineno} lee el atributo paused"
                    )
                if isinstance(node, ast.keyword) and node.arg == "paused":
                    raise AssertionError(
                        f"{path.relative_to(APP)}:{node.lineno} construye con paused="
                    )


def test_the_study_domain_is_pure_python():
    """RGB-2: the token and member rules know nothing of JWT libraries, drivers or the web."""
    domain = APP / "study" / "domain"
    for module in ("members.py", "errors.py", "ports.py", "mfa.py"):
        assert (domain / module).exists(), module
    banned = (
        "jwt",
        "cryptography",
        "psycopg",
        "fastapi",
        "pydantic",
        "httpx",
        "urllib",
        "requests",
    )
    violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in domain.rglob("*.py")
        for name in _imports(p)
        if name.split(".")[0] in banned
    ]

    assert violations == []


def test_the_study_application_layer_is_free_of_jwt_and_drivers():
    banned = ("jwt", "cryptography", "psycopg", "fastapi")
    violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in (APP / "study" / "application").rglob("*.py")
        for name in _imports(p)
        if name.split(".")[0] in banned
    ]

    assert violations == []
    assert (APP / "study" / "application" / "authenticate.py").exists()
    assert (APP / "study" / "application" / "manage_members.py").exists()


def test_only_the_study_infrastructure_imports_the_jwt_library():
    violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        for name in _imports(p)
        if name.split(".")[0] == "jwt"
        and p.relative_to(APP).parts[:2] != ("study", "infrastructure")
    ]

    assert violations == []


@pytest.mark.parametrize("adapter", ["postgres_members", "supabase_jwt_verifier"])
def test_only_the_composition_root_wires_the_study_adapters(adapter):
    violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        for name in _imports(p)
        if name.endswith(adapter) and p.relative_to(APP).as_posix() not in COMPOSITION_ROOTS
    ]

    assert violations == []


# Contexts whose use cases ask the central policy (`access`) instead of looking at roles.
POLICY_CLIENTS = (
    "lifecycle",
    "opportunity",
    "timing",
    "portfolio",
    "technical_data",
    "briefing",
    "preliminary",
    "deliverables",
    "changes",
    "risks",
    "municipal",
    "tasks",
)


def test_use_cases_do_not_decide_permissions_by_role():
    """Who may do what lives in `access.domain.policy` (RGB-4): no `Role`/`Qualification`
    comparisons in the application layer of the other contexts."""
    violations = [
        f"{p.relative_to(APP)} importa {name}"
        for context in POLICY_CLIENTS
        for p in (APP / context / "application").rglob("*.py")
        for name in _imports(p)
        if name == "backend.app.study.domain.context"
        and any(
            alias.name in ("Role", "Qualification")
            for node in ast.walk(ast.parse(p.read_text()))
            if isinstance(node, ast.ImportFrom) and node.module == name
            for alias in node.names
        )
    ]

    assert violations == []


def test_the_external_data_domain_is_pure_and_its_adapters_are_wired_by_the_composition_root():
    """RGB-24: the cadastre model and ports import no HTTP, XML or database library; the
    adapters are imported by `api/dependencies` alone."""
    banned = ("httpx", "defusedxml", "xml", "psycopg", "fastapi", "pydantic")
    domain_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in (APP / "external_data" / "domain").rglob("*.py")
        for name in _imports(p)
        if name.split(".")[0] in banned
    ]
    wiring_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        for name in _imports(p)
        if name.endswith(
            (
                "http_cadastre_gateway",
                "postgres_cadastre_cache",
                "http_plot_gateway",
                "postgres_plot_cache",
            )
        )
        and p.relative_to(APP).as_posix() not in COMPOSITION_ROOTS
    ]

    assert domain_violations == []
    assert wiring_violations == []


def test_the_technical_data_domain_is_pure_and_its_adapters_are_wired_by_the_composition_root():
    """RGB-28: the datum rules import no driver, framework or other context (the Catastro is
    mapped in the application layer); the Postgres adapters are imported by
    `api/dependencies` alone."""
    domain_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in (APP / "technical_data" / "domain").rglob("*.py")
        for name in _imports(p)
        if name.split(".")[0] in EXTERNAL
        or name.startswith("backend.app.")
        and (
            not name.startswith("backend.app.technical_data.")
            and name not in ("backend.app.shared.text", "backend.app.shared.domain.slope")
        )
    ]
    wiring_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        for name in _imports(p)
        if name.endswith(("postgres_technical_data", "postgres_technical_projects"))
        and p.relative_to(APP).as_posix() not in COMPOSITION_ROOTS
    ]

    assert domain_violations == []
    assert wiring_violations == []


def test_normative_tables_are_not_wired_into_use_cases_or_the_api_yet():
    """RGB-27: the CTE and NCSE-02 transcription needs human review before it feeds any datum;
    wiring it into `RefreshTechnicalData` or the routes is a later task."""
    domain_module = APP / "technical_data/domain/normative_tables.py"
    violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        for name in _imports(p)
        if name.endswith("normative_tables") and p != domain_module
    ]

    assert violations == []


def test_the_brief_domain_is_pure_and_its_adapter_is_wired_by_the_composition_root_only():
    """RGB-32: the brief rules import no driver, framework or other context's infrastructure; the
    Postgres adapter is imported by `api/dependencies` alone, and the brief promotion changes the
    phase only through the lifecycle's promotion service."""
    domain_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in (APP / "briefing" / "domain").rglob("*.py")
        for name in _imports(p)
        if name.split(".")[0] in EXTERNAL
        or "infrastructure" in name
        or name.startswith("backend.app.api")
    ]
    wiring_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        for name in _imports(p)
        if name.endswith("postgres_briefs")
        and p.relative_to(APP).as_posix() not in COMPOSITION_ROOTS
    ]
    promote = _imports(APP / "briefing" / "application" / "promote_brief.py")

    assert domain_violations == []
    assert wiring_violations == []
    assert "backend.app.lifecycle.application.promotion_service" in promote
    assert not [name for name in promote if "lifecycle.infrastructure" in name]
    assert not [name for name in promote if "lifecycle.domain.ports" in name]


def test_the_demo_seed_is_the_only_extra_composition_root_and_only_cli_entry_points_import_it():
    """RGB-7: the seed wires adapters like the API does, so it is a composition root, but it is
    a command line entry point: no application code (the API included) may import it.

    The staging reset (`shared/reset_staging.py`) is the only allowed importer: it is another
    command line entry point that empties the database and then delegates to the two seeds. It is
    deliberately not in COMPOSITION_ROOTS because it wires no adapter (it truncates with psycopg
    and calls `seed_dev`/`seed_demo`); it only needs the seed's entry point. Any other importer,
    and any `api`/`domain`/`application`/`infrastructure` module, breaks the rule.
    """
    reset = APP / "shared/reset_staging.py"
    reset_source = reset.read_text()
    reset_imports = _imports(reset)
    violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        for name in _imports(p)
        if name.endswith("shared.seed_demo")
        and p.relative_to(APP).as_posix() not in SEED_ENTRY_POINTS
    ]
    layer_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for layer in ("api", "domain", "application", "infrastructure")
        for p in _layer_files(layer)
        for name in _imports(p)
        if name.endswith("shared.seed_demo")
    ]

    assert COMPOSITION_ROOTS == ("api/dependencies.py", "shared/seed_demo.py")
    # The exception is real: the reset imports the seed and is a command line entry point.
    assert "backend.app.shared.seed_demo" in reset_imports
    assert "def main(" in reset_source
    assert 'if __name__ == "__main__":' in reset_source
    assert not [name for name in reset_imports if ".infrastructure" in name]
    assert violations == []
    assert layer_violations == []


def test_the_portfolio_and_to_promote_reuse_the_lifecycle_do_not_pursue_rule():
    """RGB-11 (slice A): «a project the study decided not to pursue is out» is one rule, owned by
    the lifecycle (`discards_project` and its SQL fragment `pursued_project`) and reused by the
    portfolio and the to-promote list, which never spell out the decision themselves."""
    assert "def discards_project(" in (APP / "lifecycle/domain/promotion.py").read_text()
    assert "def pursued_project(" in (APP / "lifecycle/infrastructure/pursued.py").read_text()

    violations = [
        f"{p.relative_to(APP)} escribe do_not_pursue"
        for context in ("portfolio", "to_promote")
        for p in (APP / context).rglob("*.py")
        if "do_not_pursue" in p.read_text().lower()
    ]
    adapters = (
        APP / "portfolio/infrastructure/postgres_projects.py",
        APP / "to_promote/infrastructure/postgres_candidates.py",
    )

    assert violations == []
    for adapter in adapters:
        assert "backend.app.lifecycle.infrastructure.pursued" in _imports(adapter), adapter.name


_SQL_WORDS = re.compile(r"\b(SELECT|INSERT|UPDATE|FROM|JOIN)\b")


def _sql_strings(path: Path):
    """Every string literal (f-string parts included) that looks like SQL."""
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if _SQL_WORDS.search(node.value):
                yield node.lineno, node.value


def test_no_sql_of_lifecycle_portfolio_opportunity_or_to_promote_reads_the_stored_light():
    """RGB-11 (slice C): the traffic light is calculated by `timing`; the stored column
    `projects.traffic_light` is not read nor written by any SQL of these four contexts."""
    violations = [
        f"{p.relative_to(APP)}:{line} menciona traffic_light"
        for context in ("lifecycle", "portfolio", "opportunity", "to_promote")
        for p in sorted((APP / context).rglob("*.py"))
        for line, sql in _sql_strings(p)
        if "traffic_light" in sql
    ]

    assert violations == []


def test_timing_owns_the_traffic_light_rule_and_its_sql_fragment():
    """RGB-11 (slice C): one rule (`timing/domain/traffic_light.py`), moved out of the lifecycle,
    and one SQL fragment (`timing/infrastructure/phase_clock.py`) reused by the adapters that
    need the clock, like the do-not-pursue rule is owned by the lifecycle."""
    rule = (APP / "timing/domain/traffic_light.py").read_text()
    assert "def consumption_traffic_light(" in rule
    assert "def phase_consumption(" in rule
    assert "def clock_day(" in rule
    assert "class TrafficLight" not in (APP / "lifecycle/domain/project.py").read_text()
    assert sum("def consumption_traffic_light(" in p.read_text() for p in APP.rglob("*.py")) == 1
    assert "def phase_clock_joins(" in (APP / "timing/infrastructure/phase_clock.py").read_text()

    adapters = (
        APP / "portfolio/infrastructure/postgres_projects.py",
        APP / "opportunity/infrastructure/postgres_project_sheets.py",
    )
    for adapter in adapters:
        assert "backend.app.timing.infrastructure.phase_clock" in _imports(adapter), adapter.name


def test_the_traffic_light_rule_is_pure_python():
    """RGB-11 (slice C): the rule imports only the standard library, the shared kernel and timing."""
    stdlib = {"__future__", "dataclasses", "datetime", "decimal", "enum", "fractions", "typing"}
    violations = [
        name
        for name in _imports(APP / "timing/domain/traffic_light.py")
        if name.split(".")[0] not in stdlib
        and not name.startswith("backend.app.timing.domain")
        and name != "backend.app.shared.clock"
    ]

    assert violations == []


def test_the_preliminary_package_domain_is_pure():
    """RGB-35: the package rules import no driver, framework, other layer of the context nor
    another context's infrastructure or application."""
    domain = APP / "preliminary" / "domain"
    for module in ("preliminary_package.py", "errors.py", "ports.py", "validator.py"):
        assert (domain / module).exists(), module
    violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in domain.rglob("*.py")
        for name in _imports(p)
        if name.split(".")[0] in (*EXTERNAL, "pydantic", "urllib3")
        or "infrastructure" in name
        or "application" in name
        or name.startswith("backend.app.api")
    ]

    assert violations == []


def test_the_preliminary_adapter_is_wired_by_the_composition_root_only():
    """RGB-35: the Postgres adapter of the package is imported by `api/dependencies` alone."""
    assert (APP / "preliminary/infrastructure/postgres_preliminary_packages.py").exists()
    violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        for name in _imports(p)
        if name.endswith("postgres_preliminary_packages")
        and p.relative_to(APP).as_posix() not in COMPOSITION_ROOTS
    ]

    assert violations == []


def test_the_package_promotion_changes_the_phase_only_through_the_promotion_service():
    """RGB-35: only `PromotePackage` reaches the lifecycle, and only through PromotionService;
    reading and saving the package never touch the lifecycle at all."""
    application = APP / "preliminary" / "application"
    promote = _imports(application / "promote_package.py")

    assert "backend.app.lifecycle.application.promotion_service" in promote
    assert not [name for name in promote if "lifecycle.infrastructure" in name]
    assert not [name for name in promote if "lifecycle.domain.ports" in name]
    for module in ("get_package.py", "update_package.py", "view.py"):
        imports = _imports(application / module)
        assert not [name for name in imports if "promotion_service" in name], module
        assert not [name for name in imports if "lifecycle.infrastructure" in name], module


def test_no_ai_action_writes_the_preliminary_package_or_promotes_it():
    """RGB-35, PRD rule: no AI action changes the state of a project nor writes the package. The
    AI and report packages import nothing from the preliminary context, and no module outside
    the context, its route and the composition root reaches the write use cases."""
    writers = (
        "backend.app.preliminary.application.update_package",
        "backend.app.preliminary.application.promote_package",
        "backend.app.preliminary.infrastructure",
    )
    allowed = {"api/dependencies.py", "api/preliminary_routes.py"}
    ai_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for pkg in ("ai", "report")
        for p in APP.rglob("*.py")
        if pkg in p.relative_to(APP).parts
        for name in _imports(p)
        if "preliminary" in name or "promotion_service" in name
    ]
    writer_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        if p.relative_to(APP).parts[0] != "preliminary"
        and p.relative_to(APP).as_posix() not in allowed
        for name in _imports(p)
        if name.startswith(writers)
    ]

    assert (APP / "api" / "preliminary_routes.py").exists()
    assert ai_violations == []
    assert writer_violations == []


def test_the_preliminary_routes_expose_no_ai_path():
    """RGB-35: the package routes are GET, PUT and POST /promote only; none of them mentions an
    AI actor, a suggestion or a generation."""
    source = (APP / "api" / "preliminary_routes.py").read_text().lower()

    for word in ("aiactor", "suggest", "generate", "claude", "anthropic"):
        assert word not in source, word


def test_the_deliverables_domain_is_pure_and_its_adapter_is_wired_by_the_composition_root_only():
    """RGB-36: the lifecycle rules import no driver, framework, other layer of the context nor
    another context's infrastructure; the Postgres adapter is imported by `api/dependencies`."""
    domain = APP / "deliverables" / "domain"
    for module in ("deliverable.py", "errors.py", "ports.py"):
        assert (domain / module).exists(), module
    domain_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in domain.rglob("*.py")
        for name in _imports(p)
        if name.split(".")[0] in (*EXTERNAL, "pydantic", "urllib3")
        or "infrastructure" in name
        or "application" in name
        or name.startswith("backend.app.api")
    ]
    wiring_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        for name in _imports(p)
        if name.endswith("postgres_deliverables")
        and p.relative_to(APP).as_posix() not in COMPOSITION_ROOTS
    ]

    assert domain_violations == []
    assert wiring_violations == []


def test_no_ai_action_changes_a_deliverable_or_its_documentary_status():
    """RGB-36: no AI action approves, issues or otherwise changes a documentary status. The AI
    and report packages import nothing from the deliverables context, and nobody outside the
    context, its route and the composition root reaches the write use cases."""
    writers = (
        "backend.app.deliverables.application.create_deliverable",
        "backend.app.deliverables.application.edit_deliverable",
        "backend.app.deliverables.application.transition_deliverable",
        "backend.app.deliverables.infrastructure",
    )
    allowed = {"api/dependencies.py", "api/deliverable_routes.py"}
    ai_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for pkg in ("ai", "report")
        for p in APP.rglob("*.py")
        if pkg in p.relative_to(APP).parts
        for name in _imports(p)
        if "deliverables" in name
    ]
    writer_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        if p.relative_to(APP).parts[0] != "deliverables"
        and p.relative_to(APP).as_posix() not in allowed
        for name in _imports(p)
        if name.startswith(writers)
    ]

    assert (APP / "api" / "deliverable_routes.py").exists()
    assert ai_violations == []
    assert writer_violations == []


def test_the_changes_domain_is_pure_and_its_adapter_is_wired_by_the_composition_root_only():
    """RGB-38: the change request rules import no driver, framework, other layer nor another
    bounded context (only the shared kernel); the Postgres adapters are imported by
    `api/dependencies` alone."""
    domain = APP / "changes" / "domain"
    for module in ("change_request.py", "status.py", "errors.py", "ports.py"):
        assert (domain / module).exists(), module
    domain_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in domain.rglob("*.py")
        for name in _imports(p)
        if name.split(".")[0] in (*EXTERNAL, "pydantic", "urllib3")
        or (
            name.startswith("backend.app.")
            and not name.startswith(("backend.app.changes.domain", "backend.app.shared"))
        )
        or name.startswith("backend.app.shared.db")
    ]
    wiring_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        for name in _imports(p)
        if name.endswith("postgres_change_requests")
        and p.relative_to(APP).as_posix() not in COMPOSITION_ROOTS
    ]

    assert domain_violations == []
    assert wiring_violations == []


def test_no_ai_action_changes_a_change_request_or_its_status():
    """RGB-38: no AI action creates, edits, approves or rejects a change request. The AI and
    report packages import nothing from the changes context, and nobody outside the context,
    its route and the composition root reaches the write use cases."""
    writers = (
        "backend.app.changes.application.create_change_request",
        "backend.app.changes.application.edit_change_request",
        "backend.app.changes.application.transition_change_request",
        "backend.app.changes.infrastructure",
    )
    allowed = {"api/dependencies.py", "api/change_request_routes.py"}
    ai_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for pkg in ("ai", "report")
        for p in APP.rglob("*.py")
        if pkg in p.relative_to(APP).parts
        for name in _imports(p)
        if "backend.app.changes" in name
    ]
    writer_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        if p.relative_to(APP).parts[0] != "changes" and p.relative_to(APP).as_posix() not in allowed
        for name in _imports(p)
        if name.startswith(writers)
    ]

    assert (APP / "api" / "change_request_routes.py").exists()
    assert ai_violations == []
    assert writer_violations == []


def test_the_change_request_routes_have_no_ai_path():
    """RGB-38: the change routes never call or mention an AI actor or provider."""
    source = (APP / "api" / "change_request_routes.py").read_text().lower()

    for word in ("aiactor", "suggest", "generate", "claude", "anthropic"):
        assert word not in source, word


def test_the_risks_domain_is_pure_and_its_adapters_are_wired_by_the_composition_root_only():
    """RGB-39: risks, issues and decisions import no driver, framework or other context in the
    domain (alerts arrive through the `ActiveAlerts` port); the Postgres adapters and the alerts
    adapter are imported by `api/dependencies` alone."""
    domain = APP / "risks" / "domain"
    assert (domain / "risk.py").exists() and (domain / "decision.py").exists()
    assert (domain / "ports.py").read_text().count("class ActiveAlerts") == 1
    domain_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in domain.rglob("*.py")
        for name in _imports(p)
        if name.split(".")[0] in EXTERNAL
        or name.startswith("backend.app.")
        and not name.startswith("backend.app.risks.")
        and name != "backend.app.shared.text"
    ]
    wiring_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        for name in _imports(p)
        if name.endswith(("postgres_risks", "postgres_decisions", "technical_data_alerts"))
        and p.relative_to(APP).as_posix() not in COMPOSITION_ROOTS
    ]

    assert domain_violations == []
    assert wiring_violations == []


def test_the_risks_application_reaches_alerts_only_through_its_port():
    """RGB-39: proposing a risk from an alert reads the alerts through `ActiveAlerts`; the use
    cases never import the technical data context."""
    application = APP / "risks" / "application"
    assert (application / "propose_risk_from_alert.py").exists()
    violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in application.rglob("*.py")
        for name in _imports(p)
        if name.startswith("backend.app.technical_data")
    ]

    assert violations == []


def test_ai_packages_never_reach_the_risk_register():
    """RGB-39: no AI action accepts, dismisses or closes a risk nor records a decision."""
    violations = [
        f"{p.relative_to(APP)} importa {name}"
        for pkg in ("ai", "report")
        for p in APP.rglob("*.py")
        if pkg in p.relative_to(APP).parts
        for name in _imports(p)
        if name.startswith("backend.app.risks")
    ]

    assert violations == []


def test_the_municipal_domain_is_pure_and_its_adapter_is_wired_by_the_composition_root_only():
    """RGB-37: the municipal procedure rules import no driver, framework, other layer nor another
    bounded context (only the shared text rules); the Postgres adapter is imported by
    `api/dependencies` alone."""
    domain = APP / "municipal" / "domain"
    for module in ("procedure.py", "status.py", "errors.py", "ports.py"):
        assert (domain / module).exists(), module
    domain_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in domain.rglob("*.py")
        for name in _imports(p)
        if name.split(".")[0] in EXTERNAL
        or name.startswith("backend.app.")
        and not name.startswith("backend.app.municipal.domain")
        and name != "backend.app.shared.text"
    ]
    wiring_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        for name in _imports(p)
        if name.endswith("postgres_municipal")
        and p.relative_to(APP).as_posix() not in COMPOSITION_ROOTS
    ]

    assert domain_violations == []
    assert wiring_violations == []


def test_no_ai_action_changes_the_municipal_procedure():
    """RGB-37: no AI action presents, records a requirement, corrects or grants the license. The
    AI and report packages import nothing from the municipal context, and nobody outside the
    context, its route and the composition root reaches the write use cases."""
    writers = (
        "backend.app.municipal.application.present_procedure",
        "backend.app.municipal.application.register_requirement",
        "backend.app.municipal.application.toggle_requirement_task",
        "backend.app.municipal.application.correct_requirement",
        "backend.app.municipal.application.grant_license",
        "backend.app.municipal.infrastructure",
    )
    allowed = {"api/dependencies.py", "api/municipal_routes.py"}
    ai_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for pkg in ("ai", "report")
        for p in APP.rglob("*.py")
        if pkg in p.relative_to(APP).parts
        for name in _imports(p)
        if name.startswith("backend.app.municipal")
    ]
    writer_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        if p.relative_to(APP).parts[0] != "municipal"
        and p.relative_to(APP).as_posix() not in allowed
        for name in _imports(p)
        if name.startswith(writers)
    ]

    assert (APP / "api" / "municipal_routes.py").exists()
    assert ai_violations == []
    assert writer_violations == []


def test_the_municipal_routes_have_no_ai_path():
    """RGB-37: the municipal routes never call or mention an AI actor or provider."""
    source = (APP / "api" / "municipal_routes.py").read_text().lower()

    for word in ("aiactor", "suggest", "generate", "claude", "anthropic"):
        assert word not in source, word


def test_the_export_adapters_are_wired_by_the_composition_root_only():
    """RGB-44: the snapshot reader and the PDF drawing library are reached through ports; only
    `api/dependencies` builds them, and only the infrastructure imports the PDF library."""
    wiring = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        for name in _imports(p)
        if name.endswith(("postgres_study_snapshot", "export.infrastructure.pdf_sheet"))
        and p.relative_to(APP).as_posix() not in COMPOSITION_ROOTS
    ]
    pdf_library = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        for name in _imports(p)
        if name.split(".")[0] == "fpdf" and "export/infrastructure" not in p.as_posix()
    ]

    assert wiring == []
    assert pdf_library == []
    assert (APP / "export/domain/ports.py").exists()


def test_the_tasks_domain_is_pure_and_its_adapter_is_wired_by_the_composition_root_only():
    """RGB-40: tasks and weekly commitments import no driver, framework or other context in
    the domain (only the shared text rules); the Postgres adapter is imported by
    `api/dependencies` alone."""
    domain = APP / "tasks" / "domain"
    for module in ("task.py", "commitment.py", "errors.py", "ports.py"):
        assert (domain / module).exists(), module
    domain_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in domain.rglob("*.py")
        for name in _imports(p)
        if name.split(".")[0] in EXTERNAL
        or (
            name.startswith("backend.app.")
            and not name.startswith("backend.app.tasks.")
            and name != "backend.app.shared.text"
        )
    ]
    wiring_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        for name in _imports(p)
        if name.endswith("postgres_tasks")
        and p.relative_to(APP).as_posix() not in COMPOSITION_ROOTS
    ]

    assert domain_violations == []
    assert wiring_violations == []


def test_the_tasks_application_does_not_reach_other_bounded_contexts():
    """RGB-40: the task use cases depend on the central policy, the audit log, the request
    context and the shared kernel, never on another business context or any infrastructure."""
    application = APP / "tasks" / "application"
    shared = (
        "backend.app.tasks.",
        "backend.app.access.application.",
        "backend.app.access.domain.",
        "backend.app.audit.application.",
        "backend.app.audit.domain.",
        "backend.app.shared.",
    )
    violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in application.rglob("*.py")
        for name in _imports(p)
        if name.startswith("backend.app.")
        and name != "backend.app.study.domain.context"
        and not name.startswith(shared)
        or "infrastructure" in name
    ]

    assert violations == []


def test_ai_packages_never_reach_the_task_board_or_commitments():
    """RGB-40: no AI action creates, moves, commits or discards a task nor changes the WIP limit."""
    violations = [
        f"{p.relative_to(APP)} importa {name}"
        for pkg in ("ai", "report")
        for p in APP.rglob("*.py")
        if pkg in p.relative_to(APP).parts
        for name in _imports(p)
        if name.startswith("backend.app.tasks")
    ]

    assert violations == []


def test_the_task_routes_expose_no_ai_path():
    """RGB-40: the task routes never call or mention an AI actor or provider."""
    source = (APP / "api" / "task_routes.py").read_text().lower()

    for word in ("aiactor", "suggest", "generate", "claude", "anthropic"):
        assert word not in source, word


def test_the_weekly_report_domain_is_pure_and_its_adapters_are_wired_by_the_composition_root():
    """RGB-42: the packet and the checks of the answer import no driver, framework, SDK or other
    context; only `api/dependencies` builds the adapters."""
    domain_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in (APP / "weekly_report" / "domain").rglob("*.py")
        for name in _imports(p)
        if name.split(".")[0] in (*EXTERNAL, "anthropic")
        or (
            name.startswith("backend.app.")
            and not name.startswith("backend.app.weekly_report.domain.")
            and name != "backend.app.shared.text"
        )
    ]
    wiring_violations = [
        f"{p.relative_to(APP)} importa {name}"
        for p in APP.rglob("*.py")
        for name in _imports(p)
        if name.startswith("backend.app.weekly_report.infrastructure")
        and p.relative_to(APP).as_posix() not in COMPOSITION_ROOTS
    ]

    assert domain_violations == []
    assert wiring_violations == []


def test_only_the_claude_adapter_imports_the_anthropic_sdk():
    importers = {
        p.relative_to(APP).as_posix()
        for p in APP.rglob("*.py")
        for name in _imports(p)
        if name.split(".")[0] == "anthropic"
    }

    assert importers == {"weekly_report/infrastructure/claude_draft_writer.py"}


def test_the_weekly_report_can_only_read_the_other_contexts():
    """RGB-42: no AI action changes the state of a project. From the other business contexts the
    report imports read use cases, pure rules and types, and this list is all of them."""
    allowed = {
        "backend.app.lifecycle.domain.phases",
        "backend.app.portfolio.application.queries",
        "backend.app.risks.domain.risk",
        "backend.app.tasks.domain.commitment",
        "backend.app.tasks.domain.errors",
        "backend.app.tasks.domain.ports",
        "backend.app.tasks.domain.task",
        "backend.app.timing.application.get_project_timing",
        "backend.app.timing.domain.errors",
        "backend.app.timing.domain.time_tracking",
        "backend.app.to_promote.application.missing",
        "backend.app.to_promote.domain.candidate",
        "backend.app.to_promote.domain.ports",
        "backend.app.to_promote.domain.readiness",
    }
    support = ("weekly_report", "access", "audit", "shared", "study", "api")
    reached = {
        name
        for p in (APP / "weekly_report").rglob("*.py")
        for name in _imports(p)
        if name.startswith("backend.app.") and name.split(".")[2] not in support
    }

    assert reached <= allowed
