from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.alert_rule import AlertRuleRead, AlertRuleUpdate
from app.db.models import AlertRule
from app.db.session import get_session
from app.services.alert_rules import AlertRuleService

router = APIRouter(prefix="/alert-rules", tags=["alert-rules"])


@router.get("/entity/{entity_id}", response_model=list[AlertRuleRead])
async def list_alert_rules_for_entity(
    entity_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> list[AlertRuleRead]:
    rules = await AlertRuleService().get_entity_rules(session, entity_id)
    return [AlertRuleRead.model_validate(rule) for rule in rules]


@router.patch("/{rule_id}", response_model=AlertRuleRead)
async def update_alert_rule(
    rule_id: UUID,
    payload: AlertRuleUpdate,
    session: AsyncSession = Depends(get_session),
) -> AlertRuleRead:
    rule = await session.get(AlertRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert rule not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(rule, field, value)

    await session.commit()
    await session.refresh(rule)
    return AlertRuleRead.model_validate(rule)
