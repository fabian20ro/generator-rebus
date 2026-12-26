import json

import httpx
import pytest

from tools import clue_pilot as pilot


def test_paired_generation_only_changes_dex_context():
    requests = []

    def respond(request):
        assert request.url.path == "/v1/chat/completions"
        requests.append(json.loads(request.content))
        return httpx.Response(
            200,
            json=dict(
                model=pilot.MUSE,
                choices=[
                    dict(
                        message=dict(content="Locuință pentru oameni."),
                        finish_reason="stop",
                    )
                ],
            ),
        )

    case = dict(
        original="casă",
        normalized="CASA",
        word_type="N",
        gender="F",
        dex_text="TEST_GLOSS",
    )
    with httpx.Client(
        base_url="http://local", transport=httpx.MockTransport(respond)
    ) as client:
        rows = pilot.generate(client, case)
    assert [r["context"] for r in rows] == [False, True]
    assert all(r["definition"] == "Locuință pentru oameni." for r in rows)
    assert [("TEST_GLOSS" in str(r)) for r in requests] == [False, True]
    assert all(r["model"] == pilot.MUSE and "casă" in str(r) for r in requests)


def test_sample_excludes_conflicts_unused_and_wrong_tree():
    rows = {
        k: dict(
            normalized=k,
            word_type="N",
            rarity_level=2,
            uses=1,
            morphology="attested",
            dex="compatible",
            context={"usable": 1},
        )
        for k in ["A", "B", "C", "D"]
    }
    rows["B"]["uses"] = 0
    rows["C"]["dex"] = "cache_collision"
    rows["D"]["morphology"] = "ambiguous"
    rows["E"] = {"conflict": True}
    assert [r["normalized"] for r in pilot.sample(rows)] == ["A"]


@pytest.mark.parametrize("error", [None, "model", "legend", "mass", "nan"])
def test_decision_scores_only_verified_distributions(error):
    def respond(request):
        assert request.url.path == "/v1/systemone"
        body = json.loads(request.content)
        assert body["model"] == pilot.DECISION
        assert "context" not in body["state"]["prompt"]
        answers = {}
        for name, q in body["questions"].items():
            legend = dict(zip("01234", q["criteria"], strict=True))
            if error == "legend":
                legend["0"] = "other"
            probs = dict.fromkeys(legend, 0.0)
            probs["4"] = 0.7 if error == "mass" else 1.0
            if error == "nan":
                probs["0"] = "NaN"
            answers[name] = dict(type="score", legend=legend, probabilities=probs)
        return httpx.Response(
            200,
            json=dict(
                model="wrong" if error == "model" else pilot.DECISION, answers=answers
            ),
        )

    with httpx.Client(
        base_url="http://local", transport=httpx.MockTransport(respond)
    ) as client:
        case = dict(original="casă", word_type="N", gender="F", dex_text="Locuință.")
        if error:
            with pytest.raises(ValueError):
                pilot.judge(client, case, "O locuință.")
        else:
            assert pilot.judge(client, case, "O locuință.") == dict(meaning=4, style=4)


def test_report_keeps_failures_and_compares_only_complete_pairs():
    ok = dict(
        finish="stop",
        definition="Locuință pentru oameni.",
        scores=dict(meaning=3, style=4),
    )
    bad = dict(finish="length", definition="O încercare.")
    assert pilot.rejection("CASA", bad)
    assert pilot.rejection("CASA", dict(finish="stop", definition="Casă de vacanță."))
    assert not pilot.rejection("CASA", ok)
    pairs = [
        [ok, dict(ok, scores=dict(meaning=2, style=4))],
        [dict(bad, rejected="length"), ok],
    ]
    report = pilot.summarize(pairs)
    assert report["valid"] == [1, 2]
    assert report["pairs"] == 1
    assert report["paired_means"]["meaning"] == [3, 2]
    assert pilot.summarize([[{}, ok]])["paired_means"] is None
    assert report["delta"] == dict(meaning=-1, style=0)


def test_reversed_pair_rejected_before_inference():
    batch = [dict(case={}, clues=[dict(context=True), dict(context=False)])]
    with pytest.raises(ValueError, match="pair"):
        pilot.evaluate(None, batch)


def test_controls_measure_both_axes_and_ties_are_not_wins():
    scores = dict(meaning=3, style=3)
    result = pilot.control_wins([[scores, dict(meaning=2, style=4), scores]])
    assert result == dict(meaning=1, style=0)


def test_evaluation_preserves_abstention_and_blinds_condition():
    prompts = []

    def respond(request):
        body = json.loads(request.content)
        prompts.append(json.loads(body["state"]["prompt"]))
        answers = {
            name: dict(
                type="score",
                legend=dict(zip("01234", q["criteria"], strict=True)),
                probabilities={k: int(k == "3") for k in "01234"},
            )
            for name, q in body["questions"].items()
        }
        return httpx.Response(200, json=dict(model=pilot.DECISION, answers=answers))

    case = dict(
        original="casă",
        normalized="CASA",
        word_type="N",
        gender="F",
        dex_text="Locuință.",
    )
    clues = [
        dict(context=False, finish="stop", definition="[NECLAR]"),
        dict(context=True, finish="stop", definition="Locuință pentru oameni."),
    ]
    with httpx.Client(
        base_url="http://local", transport=httpx.MockTransport(respond)
    ) as client:
        batch = [dict(case=case, clues=clues)]
        report = pilot.evaluate(client, batch)
    assert report["results"]["valid"] == [0, 1]
    assert "rejected" in report["batch"][0]["clues"][0]
    assert all(p["definition"] != "[NECLAR]" for p in prompts)
    assert prompts[-1] == dict(
        word="casă",
        pos="N",
        gender="F",
        gloss="Locuință.",
        definition="Locuință pentru oameni.",
    )
    assert "rejected" not in clues[0]
