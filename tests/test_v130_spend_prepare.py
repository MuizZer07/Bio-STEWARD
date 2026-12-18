"""STW-074: `authorize prepare spend` refuses any budget or scope that `spend check` would refuse,
before writing a pending payload or printing signing instructions."""

from steward import authorize as az
from steward import spend as sp
from steward.status import EXIT_USAGE

from test_authorize import expires, pytestmark, repo, sh  # noqa: F401
from test_spend import cfg, srepo  # noqa: F401


def _pending_files(root):
    pending_dir = root / ".steward" / "pending"
    return sorted(pending_dir.iterdir()) if pending_dir.exists() else []


def test_prepare_spend_refuses_budget_without_currency(cli, srepo):
    code, out, err = cli(
        "authorize", "prepare", "spend",
        "--object", "steward.toml",
        "--budget", "3.00",
        "--scope", "models=model-a task=DEV-165",
        "--expires", expires(),
        "--summary", "pilot calls",
    )
    assert code == EXIT_USAGE
    assert out == ""
    assert '--budget "USD 3.00" --scope "models=a,b task=X"' in err
    assert _pending_files(srepo) == []
    assert az.pending(srepo) == []
    assert az.list_tags(srepo) == []


def test_prepare_spend_refuses_scope_without_models(cli, srepo):
    for bad_scope in ("DEV-165", "-", "task=DEV-165", "models="):
        code, out, err = cli(
            "authorize", "prepare", "spend",
            "--object", "steward.toml",
            "--budget", "USD 3.00",
            "--scope", bad_scope,
            "--expires", expires(),
            "--summary", "pilot calls",
        )
        assert code == EXIT_USAGE, (bad_scope, code, err)
        assert out == ""
        assert "names no models" in err
        assert '--budget "USD 3.00" --scope "models=a,b task=X"' in err
        assert _pending_files(srepo) == []
        assert az.pending(srepo) == []
        assert az.list_tags(srepo) == []


def test_prepare_spend_refuses_model_without_price(cli, srepo):
    code, out, err = cli(
        "authorize", "prepare", "spend",
        "--object", "steward.toml",
        "--budget", "USD 3.00",
        "--scope", "models=model-a,model-z task=DEV-165",
        "--expires", expires(),
        "--summary", "pilot calls",
    )
    assert code == EXIT_USAGE
    assert out == ""
    assert "model-z" in err
    assert "[spend.prices]" in err
    assert '--budget "USD 3.00" --scope "models=a,b task=X"' in err
    assert _pending_files(srepo) == []
    assert az.pending(srepo) == []

    # Same unpriced model IS accepted when budget explicitly allows unknown prices with a call ceiling,
    # matching what `spend check` accepts (no stricter).
    code, out, err = cli(
        "authorize", "prepare", "spend",
        "--object", "steward.toml",
        "--budget", "unknown-price calls=2",
        "--scope", "models=model-z task=DEV-165",
        "--expires", expires(),
        "--summary", "pilot calls",
    )
    assert code == 0, err
    nonce = out.split("authorize sign ")[1].strip()
    code, signed_out, err = cli("authorize", "sign", nonce)
    assert code == 0, err
    tag = signed_out.split("signed ")[1].strip()
    code, check_out, err = cli("spend", "check", "model-z", "10", "10", "--authorization", tag, "--task", "DEV-165")
    assert code == 0 and "ALLOWED" in check_out, err


def test_prepare_spend_accepts_a_valid_pair_that_spend_check_accepts(cli, srepo):
    budget = "USD 3.00"
    scope = "models=model-a task=DEV-165"
    code, out, err = cli(
        "authorize", "prepare", "spend",
        "--object", "steward.toml",
        "--budget", budget,
        "--scope", scope,
        "--expires", expires(),
        "--summary", "pilot calls",
    )
    assert code == 0, err
    assert "authorize sign " in out
    nonce = out.split("authorize sign ")[1].strip()
    payload = az.parse(az.read_pending(srepo, nonce).decode("utf-8"))
    assert payload["budget"] == budget
    assert payload["scope"] == scope

    # Same values pass `spend check`'s own parsers and end-to-end `spend check`.
    parsed_budget = sp.parse_budget(payload["budget"])
    parsed_scope = sp.parse_scope(payload["scope"])
    assert parsed_budget.currency == "USD" and parsed_budget.amount == 3.0
    assert parsed_scope == {"models": ["model-a"], "task": ["DEV-165"]}

    code, signed_out, err = cli("authorize", "sign", nonce)
    assert code == 0, err
    tag = signed_out.split("signed ")[1].strip()
    code, check_out, err = cli("spend", "check", "model-a", "1000", "1000", "--authorization", tag, "--task", "DEV-165")
    assert code == 0 and "ALLOWED" in check_out, err


def test_prepare_spend_refuses_wrong_currency_and_unbounded_unknown_price(cli, srepo):
    for budget in ("EUR 3.00", "unknown-price", "unknown-price calls=0", "none"):
        code, out, err = cli(
            "authorize", "prepare", "spend",
            "--object", "steward.toml",
            "--budget", budget,
            "--scope", "models=model-a",
            "--expires", expires(),
        )
        assert code == EXIT_USAGE, (budget, code, err)
        assert out == ""
        assert '--budget "USD 3.00" --scope "models=a,b task=X"' in err
        assert _pending_files(srepo) == []


def test_prepare_spend_refuses_without_spend_table(cli, repo):
    code, out, err = cli(
        "authorize", "prepare", "spend",
        "--object", "steward.toml",
        "--budget", "USD 3.00",
        "--scope", "models=model-a",
        "--expires", expires(),
    )
    assert code == EXIT_USAGE
    assert out == ""
    assert "no [spend] table" in err
    assert _pending_files(repo) == []
