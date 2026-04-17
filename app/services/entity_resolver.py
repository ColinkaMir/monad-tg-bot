from dataclasses import dataclass, field
import re
from urllib.parse import parse_qs, urlparse

from app.domain.enums import EntityType, Network

ADDRESS_RE = re.compile(r"^0x[a-fA-F0-9]{40}$")
INTEGER_RE = re.compile(r"^\d+$")
VALIDATOR_HINT_RE = re.compile(r"(validator(?:id)?)[^\d]*(\d+)", re.IGNORECASE)


@dataclass(slots=True)
class ResolvedEntityCandidate:
    entity_type: EntityType
    network: Network
    label: str
    validator_id: int | None = None
    address: str | None = None
    rpc_url: str | None = None
    source_meta_json: dict = field(default_factory=dict)


class EntityResolver:
    def resolve(self, raw_input: str, network: Network = Network.MAINNET) -> ResolvedEntityCandidate:
        raw = raw_input.strip()
        if not raw:
            raise ValueError("Input cannot be empty")

        validator_id = self._extract_validator_id(raw)
        if validator_id is not None:
            return ResolvedEntityCandidate(
                entity_type=EntityType.VALIDATOR,
                network=network,
                label=f"Validator #{validator_id}",
                validator_id=validator_id,
                source_meta_json={"raw_input": raw_input},
            )

        if ADDRESS_RE.fullmatch(raw):
            normalized = raw.lower()
            short = f"{normalized[:8]}...{normalized[-6:]}"
            return ResolvedEntityCandidate(
                entity_type=EntityType.DELEGATOR,
                network=network,
                label=f"Delegator {short}",
                address=normalized,
                source_meta_json={"raw_input": raw_input},
            )

        parsed = urlparse(raw)
        if parsed.scheme in {"http", "https"} and parsed.netloc:
            hinted_validator_id = self._extract_validator_id_from_url(parsed)
            if hinted_validator_id is not None:
                return ResolvedEntityCandidate(
                    entity_type=EntityType.VALIDATOR,
                    network=network,
                    label=f"Validator #{hinted_validator_id}",
                    validator_id=hinted_validator_id,
                    source_meta_json={"raw_input": raw_input, "source_url": raw},
                )

            host_label = parsed.netloc.replace("www.", "")
            return ResolvedEntityCandidate(
                entity_type=EntityType.RPC,
                network=network,
                label=f"RPC {host_label}",
                rpc_url=raw,
                source_meta_json={"raw_input": raw_input},
            )

        raise ValueError(
            "Unsupported input. Send validatorId, 0x-address, RPC URL or validator link."
        )

    def _extract_validator_id(self, raw: str) -> int | None:
        if INTEGER_RE.fullmatch(raw):
            return int(raw)

        match = VALIDATOR_HINT_RE.search(raw)
        if match:
            return int(match.group(2))
        return None

    def _extract_validator_id_from_url(self, parsed_url) -> int | None:
        query = parse_qs(parsed_url.query)
        for key in ("validatorId", "validator_id", "id"):
            values = query.get(key, [])
            if values and INTEGER_RE.fullmatch(values[0]):
                return int(values[0])

        path_match = VALIDATOR_HINT_RE.search(parsed_url.path)
        if path_match:
            return int(path_match.group(2))
        return None

