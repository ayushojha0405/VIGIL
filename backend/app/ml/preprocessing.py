"""ML input extraction and contextualization helpers for backend inference."""

from pydantic import BaseModel

from ..ingestion.normalizer import clean_text_preserve_case
from ..ingestion.preprocessing import PreprocessedCall, extract_utterances_with_context
from ..schemas.transcript import SpeakerRole


class SemanticInputSample(BaseModel):
    """Normalized agent utterance paired with surrounding conversation context."""

    utterance_index: int
    speaker: str
    timestamp: float
    raw_text: str
    target_text: str
    context_text: str


def prepare_semantic_inputs(
    call: PreprocessedCall,
    *,
    context_window: int = 2,
) -> list[SemanticInputSample]:
    """Extract agent turns and causal preceding dialogue windows for ML classification."""
    windows = extract_utterances_with_context(
        call.utterances,
        target_role=SpeakerRole.AGENT,
        context_window=context_window,
        include_following=False,
    )
    samples: list[SemanticInputSample] = []
    for window in windows:
        target = window.target
        samples.append(
            SemanticInputSample(
                utterance_index=target.index,
                speaker=target.raw_speaker,
                timestamp=target.timestamp,
                raw_text=target.raw_text,
                target_text=clean_text_preserve_case(target.raw_text),
                context_text=window.formatted_context,
            )
        )
    return samples
