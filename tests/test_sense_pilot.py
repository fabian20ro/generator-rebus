import json

import httpx
import pytest

from tools import sense_pilot as pilot


@pytest.mark.parametrize(
    "instances", [[], ["other"], ["muse", "other"], ["muse", "muse"]]
)
def test_refuse_autoload_or_shared_server(instances):
    def respond(request):
        assert request.method == "GET"
        return httpx.Response(
            200,
            json={
                "models": [
                    {"key": name, "loaded_instances": [{"id": name}]}
                    for name in instances
                ]
            },
        )

    with httpx.Client(
        base_url="http://local", transport=httpx.MockTransport(respond)
    ) as client:
        with pytest.raises(ValueError):
            pilot.require_only(client, "muse")


case = dict(
    normalized="CASA",
    original="casă",
    word_type="N",
    gender="F",
    dex_text="- Locuință pentru oameni.\n- Familie.",
)


def test_same_reference_and_settings_but_only_candidate_gets_factual_constraints():
    calls = []

    def respond(request):
        if request.method == "GET":
            return httpx.Response(
                200, json={"models": [{"key": pilot.MUSE, "loaded_instances": ["one"]}]}
            )
        calls.append(json.loads(request.content))
        return httpx.Response(
            200,
            json=dict(
                model=pilot.MUSE,
                choices=[
                    dict(
                        finish_reason="stop",
                        message=dict(content="Adăpost pentru oameni."),
                    )
                ],
            ),
        )

    with httpx.Client(
        base_url="http://local", transport=httpx.MockTransport(respond)
    ) as client:
        pair = pilot.generate(client, case)
    assert pair["case"]["dex_text"] == "- Locuință pentru oameni."
    a, b = [c.pop("messages") for c in calls]
    assert calls[0] == calls[1]
    assert "Familie." not in str(a + b)
    assert b[1]["content"].startswith(a[1]["content"])
    assert (
        "fiecare detaliu" in b[1]["content"]
        and "fiecare detaliu" not in a[1]["content"]
    )


def test_claims_must_cover_the_original_clue_before_any_scoring():
    clue = dict(definition="Locuință cu ferestre.", finish="stop")
    for parts in ([], ["Locuință"], ["Locuință", " "], ["Locuință", "din lemn."]):
        with pytest.raises(ValueError):
            pilot.validate_parts(clue, parts)


def test_decision_receives_one_highlight_at_a_time_with_full_context():
    prompts = []

    def respond(request):
        if request.method == "GET":
            return httpx.Response(
                200,
                json={"models": [{"key": pilot.DECISION, "loaded_instances": ["one"]}]},
            )
        body = json.loads(request.content)
        assert body["model"] == pilot.DECISION
        prompts.append(json.loads(body["state"]["prompt"]))
        answers = {}
        for name, q in body["questions"].items():
            answers[name] = dict(
                type="score",
                legend=dict(zip("01234", q["criteria"], strict=True)),
                probabilities={
                    k: int(k == ("4" if len(prompts) == 1 else "0")) for k in "01234"
                },
            )
        return httpx.Response(200, json=dict(model=pilot.DECISION, answers=answers))

    with httpx.Client(
        base_url="http://local", transport=httpx.MockTransport(respond)
    ) as client:
        result = pilot.score(
            client, dict(case, dex_text="- Locuință."), ["Adăpost", "din lemn."]
        )
    assert [p["definition"] for p in prompts] == [
        "[Adăpost] din lemn.",
        "Adăpost [din lemn.]",
        "Adăpost din lemn.",
    ]
    assert result["support"] == 0 and result["contradiction"] == 4


def test_report_counts_abstentions_but_compares_only_complete_pairs():
    a = dict(support=1, contradiction=0, meaning=3, style=3)
    b = dict(support=4, contradiction=1, meaning=3, style=3)
    result = pilot.summarize(
        [dict(current=a, grounded=b), dict(current=None, grounded=a)]
    )
    assert result["valid"] == {"current": 1, "grounded": 2}
    assert result["pairs"] == 1
    assert result["delta"] == {
        "support": 3,
        "contradiction": 1,
        "meaning": 0,
        "style": 0,
    }
    assert pilot.summarize([dict(current=None, grounded=a)])["delta"] is None


def test_annotation_sheet_hides_arms_and_rejects_stale_text_before_model_calls():
    row = dict(
        case=dict(case, dex_text="- Locuință."),
        current=dict(definition="Adăpost pentru oameni.", finish="stop"),
        grounded=dict(definition="[NECLAR]", finish="stop"),
    )
    batch = [row]
    sheet = pilot.sheet(batch)
    assert list(sheet.values()) == [["Adăpost pentru oameni."]]
    row["current"]["definition"] = "Adăpost din lemn."
    with pytest.raises(ValueError, match="annotation"):
        pilot.evaluate(None, batch, sheet)


def test_whole_clue_precision_and_style_do_not_replace_claim_scores():
    a = dict(support=1, contradiction=0, meaning=4, style=3)
    b = dict(support=4, contradiction=1, meaning=2, style=3)
    delta = pilot.summarize([dict(current=a, grounded=b)])["delta"]
    assert delta == dict(support=3, contradiction=1, meaning=-2, style=0)


def test_sheet_rejects_repeated_words_in_a_six_file_batch(tmp_path, monkeypatch):
    pair = dict(
        case=case,
        current=dict(definition="Locuință pentru oameni.", finish="stop"),
        grounded=dict(definition="[NECLAR]", finish="stop"),
    )
    for i in range(6):
        (tmp_path / f"{i}.json").write_text(json.dumps(pair))
    monkeypatch.setattr("sys.argv", ["sense_pilot", "--out", str(tmp_path), "sheet"])
    with pytest.raises(ValueError, match="duplicate"):
        pilot.main()
    assert not (tmp_path / "parts.json").exists()


def test_report_distinguishes_literal_reuse_from_semantic_support():
    assert (
        pilot.shared_trigrams(
            "- Care aleargă foarte repede.", "Care aleargă, foarte iute."
        )
        == 1
    )
    assert pilot.shared_trigrams("- Care aleargă foarte repede.", "Iute la fugă.") == 0
