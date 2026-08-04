"""Shared helpers for BHS / acceptance packet modules.

Extracted to close structural DEFER items:
- dup-01: identical ``_mapping`` / ``as_mapping`` copies
- dup-03: parameterized recursive overclaim walker (packets supply key sets)

Packets may keep thin local aliases for call-site stability.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Set
from typing import Any


def as_mapping(value: Any) -> Mapping[str, Any]:
    """Return value when it is a Mapping; otherwise an empty dict."""
    return value if isinstance(value, Mapping) else {}


# Historical local name used across packets.
_mapping = as_mapping


def reject_recursive_overclaims(
    value: Any,
    *,
    rejected: list[str],
    message_suffix: str,
    path: str = "",
    boolean_keys: Set[str],
    score_keys: Set[str],
    status_keys: Set[str],
    full_score: int = 100,
    is_claiming_status: Callable[[Any], bool] | None = None,
) -> None:
    """Walk nested JSON-like values and reject boolean/score/status overclaims.

    Packet modules supply their local claim-key sets and status predicate so
    specialized packets keep policy control without re-copying the walker.
    """
    status_pred = is_claiming_status or (lambda _v: False)
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered in boolean_keys and nested is True:
                rejected.append(f"{nested_path} must not be true {message_suffix}")
            if lowered in score_keys and nested == full_score:
                rejected.append(f"{nested_path} must not be 100 {message_suffix}")
            if lowered in status_keys and status_pred(nested):
                rejected.append(
                    f"{nested_path} must not claim acceptance, approval, score100, "
                    f"or claimability {message_suffix}"
                )
            reject_recursive_overclaims(
                nested,
                rejected=rejected,
                message_suffix=message_suffix,
                path=nested_path,
                boolean_keys=boolean_keys,
                score_keys=score_keys,
                status_keys=status_keys,
                full_score=full_score,
                is_claiming_status=status_pred,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            reject_recursive_overclaims(
                nested,
                rejected=rejected,
                message_suffix=message_suffix,
                path=f"{path}[{index}]",
                boolean_keys=boolean_keys,
                score_keys=score_keys,
                status_keys=status_keys,
                full_score=full_score,
                is_claiming_status=status_pred,
            )


def walk_json_tree(
    value: Any,
    *,
    on_mapping_entry: Callable[[str, Any, str], None],
    path: str = "",
) -> None:
    """Recursively walk Mapping/list trees; invoke on_mapping_entry for each map key.

    Packet modules supply policy in ``on_mapping_entry`` so the recursive walk
    structure is not copy-pasted (dup-03).
    """
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            on_mapping_entry(key_text, nested, nested_path)
            walk_json_tree(
                nested, on_mapping_entry=on_mapping_entry, path=nested_path
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            walk_json_tree(
                nested,
                on_mapping_entry=on_mapping_entry,
                path=f"{path}[{index}]",
            )

