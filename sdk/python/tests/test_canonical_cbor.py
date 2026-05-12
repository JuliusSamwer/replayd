"""RFC-0001 §6.2: canonical CBOR must produce byte-identical output for
semantically equal inputs.

This is the load-bearing property of the spec: two implementations that
encode the same value must produce the same CID.
"""

from replayd._cbor import encode_canonical


def test_map_key_order_does_not_matter() -> None:
    a = {"a": 1, "b": 2, "c": 3}
    b = {"c": 3, "a": 1, "b": 2}
    assert encode_canonical(a) == encode_canonical(b)


def test_nested_maps_canonicalized() -> None:
    a = {"outer": {"a": 1, "b": 2}, "extra": True}
    b = {"extra": True, "outer": {"b": 2, "a": 1}}
    assert encode_canonical(a) == encode_canonical(b)


def test_list_order_is_preserved() -> None:
    # Lists are ordered; reordering changes the encoding.
    assert encode_canonical([1, 2, 3]) != encode_canonical([3, 2, 1])


def test_integer_minification() -> None:
    # Integers MUST use the smallest representation.
    # 0 fits in a one-byte unsigned major-type-0; the encoded form is a single byte 0x00.
    assert encode_canonical(0) == b"\x00"
    # 23 is still in the immediate-form range (major-type-0 immediate); 0x17.
    assert encode_canonical(23) == b"\x17"
    # 24 requires one additional byte (major-type-0 + 1-byte uint).
    assert encode_canonical(24) == b"\x18\x18"


def test_repeated_encodings_are_deterministic() -> None:
    value = {"k": "v", "n": 42, "lst": [1, 2, 3], "obj": {"a": 1}}
    runs = {encode_canonical(value) for _ in range(50)}
    assert len(runs) == 1
