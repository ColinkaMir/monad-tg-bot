from dataclasses import dataclass


@dataclass(slots=True)
class RenderedNotification:
    title: str
    body: str


def render_event_message(event_type: str, body: str) -> RenderedNotification:
    return RenderedNotification(title=event_type.replace("_", " ").title(), body=body)

