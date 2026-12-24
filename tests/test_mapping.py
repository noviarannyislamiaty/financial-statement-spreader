import pytest

from spreader.blindset import BLIND_CASES
from spreader.mapping import (UNMAPPED, LLMMapper, Mapper, build_prompt, evaluate, heldout_cases,
                              normalize, train_cases)


def test_known_labels_map_perfectly():
    assert evaluate(Mapper(), train_cases())["accuracy"] == 1.0


def test_heldout_v1_accuracy():
    assert evaluate(Mapper(), heldout_cases())["accuracy"] >= 0.95


def test_blind_v2_accuracy_and_rules_beat_fuzzy():
    rules = evaluate(Mapper(), BLIND_CASES)["accuracy"]
    fuzzy = evaluate(Mapper(use_rules=False), BLIND_CASES)["accuracy"]
    assert rules >= 0.80
    assert rules > fuzzy


def test_heldout_and_train_sets_do_not_overlap():
    train = {(normalize(l), s) for l, s, _, _ in train_cases()}
    for label, st, _, _ in heldout_cases() + BLIND_CASES:
        assert (normalize(label), st) not in train, label


@pytest.mark.parametrize("label,statement,section,expected", [
    ("Earnings before interest and taxes", "IS", "", "IS.EBIT"),
    ("Profit before income tax", "IS", "", "IS.EBT"),
    ("Provision for income taxes", "IS", "", "IS.TAX"),
    ("Depreciation of property and equipment", "IS", "", "IS.DA"),
    ("Sales, general & admin", "IS", "", "IS.SGA"),
    ("Current maturities of long-term debt", "BS", "current", "BS.STD"),
    ("Long-term debt, net of current portion", "BS", "noncurrent", "BS.LTD"),
    ("Property and equipment, net of depreciation", "BS", "noncurrent", "BS.PPE"),
    ("Common stock", "BS", "equity", "BS.SC"),
    ("Deferred tax liabilities", "BS", "noncurrent", "BS.ONCL"),
    ("NET INCOME ATTRIBUTABLE TO OWNERS", "IS", "", "IS.NI"),
    ("TOTAL LIABILITIES AND STOCKHOLDERS' EQUITY", "BS", "", "BS.TLE"),
])
def test_tricky_labels(label, statement, section, expected):
    assert Mapper().map(label, statement, section).code == expected


def test_statement_context_disambiguates_provisions():
    assert Mapper().map("Provisions", "BS").code == "BS.ONCL"
    assert Mapper().map("Provision for taxes", "IS").code == "IS.TAX"


def test_gibberish_is_flagged_for_review():
    m = Mapper().map("Zxqv wombat", "IS")
    assert m.needs_review


class FakeLLM:
    def __init__(self, answer):
        self.answer = answer
        self.prompts = []

    def complete(self, prompt):
        self.prompts.append(prompt)
        return self.answer


def test_llm_mapper_fixes_low_confidence_line():
    fake = FakeLLM('{"Zxqv wombat": "IS.REV"}')
    out = LLMMapper(fake).map_many([("Zxqv wombat", "IS", ""), ("Net sales", "IS", "")])
    assert out[0].code == "IS.REV" and out[0].method == "llm"
    assert out[1].method == "exact"
    assert "Zxqv wombat" in fake.prompts[0] and "Net sales" not in fake.prompts[0].split("Labels:")[1]


def test_llm_mapper_rejects_unknown_or_wrong_statement_codes():
    fake = FakeLLM('{"Zxqv wombat": "BS.CASH", "Qqq": "NOT.A.CODE"}')
    out = LLMMapper(fake).map_many([("Zxqv wombat", "IS", ""), ("Qqq", "IS", "")])
    assert all(m.method != "llm" for m in out)


def test_llm_mapper_survives_non_json_and_accepts_fenced_json():
    bad = LLMMapper(FakeLLM("sorry, I cannot")).map_many([("Zxqv wombat", "IS", "")])
    assert bad[0].method != "llm"
    fenced = LLMMapper(FakeLLM('```json\n{"Zxqv wombat": "IS.INT"}\n```')).map_many(
        [("Zxqv wombat", "IS", "")])
    assert fenced[0].code == "IS.INT"


def test_llm_not_called_when_everything_is_confident():
    fake = FakeLLM("{}")
    LLMMapper(fake).map_many([("Net sales", "IS", ""), ("Total assets", "BS", "")])
    assert fake.prompts == []


def test_llm_mapper_accepts_plain_callable():
    out = LLMMapper(lambda p: '{"Zxqv wombat": "IS.TAX"}').map_many([("Zxqv wombat", "IS", "")])
    assert out[0].code == "IS.TAX"


def test_prompt_lists_all_accounts():
    p = build_prompt([("x", "IS", "")])
    assert "IS.REV" in p and "BS.TLE" in p and UNMAPPED in p
