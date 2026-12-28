import json
from unittest.mock import patch

from rebus_generator.domain.pipeline_state import WorkingClue, WorkingPuzzle
from rebus_generator.platform.io.dex_cache import DexProvider


def tree(name, label, definition):
    return (
        f'<h3 class="tree-heading"><div>{name}<span class="tree-pos-info">{label}</span></div></h3>'
        f'<div class="tree-body"><span class="tree-def html">{definition}</span></div>'
    )


def puzzle():
    state = WorkingPuzzle(
        title="",
        size=4,
        grid=[],
        horizontal_clues=[WorkingClue(1, "CASA", "casă", word_type="N")],
        vertical_clues=[],
    )
    state.metadata["resolved_word_metadata"] = {
        "CASA": dict(
            source="loc6", original="casă", word_type="N", gender="F", loc_ids=[1]
        )
    }
    return state


def provider(tmp_path, state, html):
    (tmp_path / "CASA.json").write_text(
        json.dumps(dict(word="CASA", original="casa", status="ok", html=html))
    )
    with patch(
        "rebus_generator.platform.io.dex_cache.create_provider",
        return_value=DexProvider(local_cache_dir=tmp_path),
    ):
        return DexProvider.for_puzzle(state)


def test_loc_rescue_skips_oversized_gloss_instead_of_truncating(tmp_path):
    from rebus_generator.domain.pipeline_state import inject_word_metadata
    from rebus_generator.workflows.run_all.generate_attempt import (
        rescue_unresolved_generated_definitions,
    )
    from tools.lexical_audit import review_context

    state = puzzle()
    inject_word_metadata(state, state.metadata["resolved_word_metadata"])
    html = tree(
        "casă",
        "substantiv feminin",
        "Locuință permanentă " * 12
        + '</span><span class="tree-def html">Clădire de locuit.',
    )
    dex = provider(tmp_path, state, html)
    with patch(
        "rebus_generator.workflows.run_all.generate_attempt.apply_scored_canonical_fallbacks"
    ):
        rescue_unresolved_generated_definitions(
            puzzle=state,
            puzzle_identity="test",
            dex=dex,
            client=None,
            runtime=None,
            multi_model=False,
            seed_parts=(),
        )
    assert state.horizontal_clues[0].current.definition == "Clădire de locuit."
    assert review_context(html, "CASA", "casă", "N", "F")["usable"] == 1


def test_loc_context_uses_only_exact_tree_in_mixed_cached_page(tmp_path):
    html = (
        tree("casa", "verb", "A anula.")
        + tree("casă", "substantiv neutru", "Gen greșit.")
        + tree(
            'c<span class="tonic-accent">a</span>să',
            "substantiv feminin",
            "O <span>locuință</span> permanentă.",
        )
        + '<h6>Etimologie</h6><span class="tree-def html">Din latină.</span>'
    )
    dex = provider(tmp_path, puzzle(), html)
    assert dex.get("CASA", "casă") == "- O locuință permanentă."
    assert dex.lookup("CASA") == dex.as_dict()["CASA"] == "- O locuință permanentă."


def test_direct_generation_binds_each_compound_before_prefetch(tmp_path):
    from rebus_generator.platform.io.markdown_io import ClueEntry, PuzzleData
    from rebus_generator.workflows.generate.define import (
        generate_definitions_for_puzzle,
    )

    data = PuzzleData(horizontal_clues=[ClueEntry(1, "CASA - AI", "", "")])
    rows = puzzle().metadata["resolved_word_metadata"]
    rows["AI"] = dict(source="loc6", original="ai", gender="M", word_type="N")
    for key, meta in rows.items():
        html = tree(meta["original"], "substantiv feminin", "O locuință permanentă.")
        (tmp_path / f"{key}.json").write_text(
            json.dumps(dict(word=key, status="ok", html=html))
        )
    with (
        patch(
            "rebus_generator.platform.io.dex_cache.create_provider",
            return_value=DexProvider(local_cache_dir=tmp_path),
        ),
        patch("rebus_generator.workflows.generate.define.ClueCanonService"),
        patch(
            "rebus_generator.workflows.generate.define.generate_definitions_for_state"
        ) as generate,
    ):
        generate_definitions_for_puzzle(data, None, metadata=rows)
    assert generate.call_args.kwargs["dex"].as_dict() == {
        "CASA": "- O locuință permanentă."
    }
    assert [c.word_original for c in data.horizontal_clues] == ["casă", "ai"]


def test_loc_can_refresh_expired_negative_entry(tmp_path):
    (tmp_path / "CASA.json").write_text(
        json.dumps(dict(word="CASA", status="not_found", html=""))
    )
    html = tree("casă", "substantiv feminin", "Locuință permanentă.")
    with (
        patch(
            "rebus_generator.platform.io.dex_cache.create_provider",
            return_value=DexProvider(local_cache_dir=tmp_path),
        ),
        patch(
            "rebus_generator.platform.io.dex_cache.fetch_from_dexonline",
            return_value=(html, "ok"),
        ) as fetch,
        patch.object(DexProvider, "_respect_crawl_delay"),
    ):
        dex = DexProvider.for_puzzle(puzzle())
    fetch.assert_called_once_with("casă")
    assert dex.lookup("CASA") == "- Locuință permanentă."


def test_loc_rejects_misfiled_cache_even_if_page_includes_matching_tree(tmp_path):
    html = tree("casă", "substantiv feminin", "Locuință permanentă.")
    (tmp_path / "CASA.json").write_text(
        json.dumps(dict(word="ALT", original="alt", status="ok", html=html))
    )
    with patch(
        "rebus_generator.platform.io.dex_cache.create_provider",
        return_value=DexProvider(local_cache_dir=tmp_path),
    ):
        assert DexProvider.for_puzzle(puzzle()).lookup("CASA") is None


def test_review_measures_usable_context_without_confusing_redirects_with_clues():
    from tools.lexical_audit import review_context

    html = tree("casa", "verb", "A anula.") + tree(
        "casă",
        "substantiv feminin",
        'Vezi domiciliu.</span><span class="tree-def html">O locuință permanentă.',
    )
    assert review_context(html, "CASA", "casă", "N", "F") == dict(
        legacy=3, scoped=1, usable=1
    )
    assert (
        review_context(
            tree("casă", "substantiv feminin", "Casă de locuit."),
            "CASA",
            "casă",
            "N",
            "F",
        )["usable"]
        == 0
    )


def test_unresolved_loc_clue_cannot_inherit_unscoped_fallbacks(tmp_path):
    from rebus_generator.domain.pipeline_state import inject_word_metadata
    from rebus_generator.workflows.run_all.generate_attempt import (
        rescue_unresolved_generated_definitions,
    )
    from types import SimpleNamespace

    state = puzzle()
    inject_word_metadata(state, state.metadata["resolved_word_metadata"])
    dex = provider(tmp_path, state, tree("casa", "verb", "A anula."))
    with (
        patch("rebus_generator.workflows.canonicals.scored_fallbacks.ClueCanonStore"),
        patch(
            "rebus_generator.workflows.canonicals.scored_fallbacks.ClueCanonService"
        ) as service,
        patch(
            "rebus_generator.workflows.run_all.generate_attempt.valid_short_word_clues_for",
            return_value=[SimpleNamespace(definition="A anula.")],
        ),
    ):
        service.return_value.select_scored_fallback_with_detail.return_value = (
            None,
            "none",
        )
        rescue_unresolved_generated_definitions(
            puzzle=state,
            puzzle_identity="test",
            dex=dex,
            client=None,
            runtime=None,
            multi_model=False,
            seed_parts=(),
        )
        service.return_value.select_scored_fallback_with_detail.assert_not_called()
    assert not state.horizontal_clues[0].current.definition


def test_loc_prompts_pin_gender_and_do_not_mix_short_answer_hints():
    from rebus_generator.platform.llm import prompt_builders as builders

    with (
        patch.object(builders, "short_word_prompt_context", return_value="ALT SENS"),
        patch.dict(builders.ENGLISH_HOMOGRAPH_HINTS, {"AI": "NEPOTRIVIT"}),
    ):
        for prompt in (
            builders._build_generate_prompt(
                "ai", "AI", 2, word_type="N", loc6_gender="M"
            ),
            builders._build_rewrite_prompt(
                "ai", "AI", "vechi", "", "", word_type="N", loc6_gender="M"
            ),
        ):
            assert "masculin" in prompt
            assert "ALT SENS" not in prompt and "NEPOTRIVIT" not in prompt


def test_generation_omits_normalized_only_examples_for_loc6(tmp_path):
    from unittest.mock import Mock
    from rebus_generator.domain.pipeline_state import inject_word_metadata
    from rebus_generator.workflows.generate.define import (
        generate_definition_for_working_clue,
    )

    state = puzzle()
    inject_word_metadata(state, state.metadata["resolved_word_metadata"])
    dex = provider(
        tmp_path, state, tree("casă", "substantiv feminin", "Locuință permanentă.")
    )
    canon = Mock()
    canon.fetch_prompt_examples.return_value = ["A anula."]
    with patch(
        "rebus_generator.workflows.generate.define.generate_definition",
        return_value="Locuință.",
    ) as generate:
        generate_definition_for_working_clue(
            state.horizontal_clues[0], None, theme="", dex=dex, clue_canon=canon
        )
    assert generate.call_args.kwargs["dex_definitions"] == "- Locuință permanentă."
    assert generate.call_args.kwargs["existing_canonical_definitions"] == []
    assert generate.call_args.kwargs["loc6_gender"] == "F"
    canon.fetch_prompt_examples.assert_not_called()


def test_loc_identity_never_falls_back_to_unrelated_or_ambiguous_trees(tmp_path):
    html = tree("casă", "substantiv feminin", "O locuință permanentă.")
    assert (
        provider(
            tmp_path,
            puzzle(),
            html + tree("casă", "substantiv feminin", "Instituție financiară."),
        ).lookup("CASA")
        is None
    )
    assert (
        provider(tmp_path, puzzle(), tree("casa", "verb", "A anula.")).lookup("CASA")
        is None
    )
    assert provider(tmp_path, puzzle(), html).get("CASA", "casa") is None
    legacy = puzzle()
    legacy.metadata.clear()
    assert provider(tmp_path, legacy, tree("casa", "verb", "A anula.")).lookup("CASA")

def test_loc_examples_and_expressions_do_not_displace_direct_senses(tmp_path):
    html = tree("casă", "substantiv feminin", "Locuință permanentă.")
    quote = '<li class="type-example depth-1"><span class="tree-def html">Citat literar.</span></li>'
    html += (
        '<ul><li class="type-expression depth-0"><span class="tree-def html">Locuțiune.</span>'
        '<ul><li class="type-meaning depth-1"><span class="tree-def html">Sens al expresiei.</span></li></ul></li>'
        + "".join(quote.replace("Citat", f"Citat {i}") for i in range(9))
        + '<li class="type-meaning depth-0"><span class="tree-def html">Instituție financiară.</span></li></ul>'
    )
    assert provider(tmp_path, puzzle(), html).lookup("CASA") == "- Locuință permanentă.\n- Instituție financiară."

def test_loc_multiword_subentry_is_not_a_sense_of_the_single_answer(tmp_path):
    html = tree("casă", "substantiv feminin", "Locuință.")
    html += '<li class="type-meaning depth-1"><span class="tree-def html">Casă de marcat = aparat fiscal.</span></li>'
    assert provider(tmp_path, puzzle(), html).lookup("CASA") == "- Locuință."

def test_loc_keeps_qualified_single_word_sense_with_equals(tmp_path):
    html = tree("casă", "substantiv feminin", "(Regional) Casă = locuință.")
    assert provider(tmp_path, puzzle(), html).lookup("CASA") == "- (Regional) Casă = locuință."
