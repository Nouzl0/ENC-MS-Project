import json

from enc_ms_project import twin


def _twin(dt_id, model, **props):
    return {"$dtId": dt_id, "$metadata": {"$model": model}, **props}


def test_models_are_dtdl_v2_and_consistent():
    ids = [m["@id"] for m in twin.MODELS]
    assert len(ids) == len(set(ids))
    for m in twin.MODELS:
        assert m["@context"] == "dtmi:dtdl:context;2"
        assert m["@type"] == "Interface"
        for c in m["contents"]:
            assert 1 <= len(c["name"]) <= 64
            if c["@type"] == "Relationship":
                assert c["target"] in ids
            # DTDL v2 does not allow Array in properties
            assert not (isinstance(c.get("schema"), dict) and c["schema"].get("@type") == "Array")
    assert twin.check_graph(twin.MODELS, [], []) == []


def test_check_graph_finds_problems():
    twins = [
        _twin("brno", twin.CITY, name="Brno"),
        _twin("seg1", twin.SEGMENT, aadt=1000.0, hourlyNoiseDb={"00": 50.0}),
        _twin("bad", twin.SEGMENT, notAProperty=1),
    ]
    rels = [
        {"$sourceId": "brno", "$relationshipId": "r1", "$targetId": "seg1", "$relationshipName": "hasSegment"},
        {"$sourceId": "brno", "$relationshipId": "r2", "$targetId": "missing", "$relationshipName": "hasSegment"},
        {"$sourceId": "seg1", "$relationshipId": "r3", "$targetId": "brno", "$relationshipName": "exposes"},
    ]
    errs = twin.check_graph(twin.MODELS, twins, rels)
    assert any("notAProperty" in e for e in errs)
    assert any("missing endpoint" in e for e in errs)
    assert any("target model mismatch" in e for e in errs)
    assert not any("seg1: property" in e for e in errs)


def test_ndjson_sections_in_order():
    twins = [_twin("brno", twin.CITY, name="Brno"), _twin("seg1", twin.SEGMENT)]
    rels = [{"$sourceId": "brno", "$relationshipId": "r1", "$targetId": "seg1", "$relationshipName": "hasSegment"}]
    lines = list(twin.ndjson_lines(twin.MODELS, twins, rels))
    sections = [x["Section"] for x in lines if "Section" in x]
    assert sections == ["Header", "Models", "Twins", "Relationships"]
    assert lines[-1] == {"$dtId": "brno", "$relationshipId": "r1", "$targetId": "seg1",
                         "$relationshipName": "hasSegment"}
    assert all(json.dumps(x) for x in lines)
