from decimal import Decimal
from uuid import UUID

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.keyboards.alert_rules import build_alert_rule_keyboard
from app.bot.states.watch_create import AddWatchState
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.domain.enums import EntityType, Network
from app.services.alert_rule_editor import parse_alert_rule_edit
from app.services.alert_rules import AlertRuleService
from app.services.entity_resolver import EntityResolver
from app.services.rpc_monitor import RpcMonitorService
from app.services.staking_monitor import StakingMonitorService
from app.services.users import get_or_create_user
from app.services.watches import (
    build_watch_summary,
    create_watch_from_candidate,
    format_watch_line,
    get_last_event,
    get_latest_snapshot,
    get_user_watch,
    list_user_watches,
    pretty_status_text,
)

router = Router()


def _default_network() -> Network:
    raw_network = get_settings().default_network.strip().lower()
    try:
        return Network(raw_network)
    except ValueError:
        return Network.MAINNET


@router.message(Command("start"))
async def cmd_start(message: Message) -> None:
    network = _default_network().value
    await message.answer(
        f"MonatTGbot is running.\n"
        f"Default network: {network}.\n"
        "Commands: /add, /list, /status, /check, /help.\n"
        "The bot recognizes validatorId, 0x-address, RPC URL, and validator links."
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    network = _default_network().value
    await message.answer(
        f"Default network: {network}.\n"
        "Examples:\n"
        "/add 128\n"
        "/add 0x0123456789abcdef0123456789abcdef01234567\n"
        "/add https://rpc.example.com\n"
        "/list\n"
        "/status <watch_id>\n"
        "/check <watch_id> - run a watch check manually\n"
        "/alerts <watch_id> - show alert rules\n"
        "/alertset <rule_id> on|off severity=warning cooldown=600 value=5 percent=10 minsev=warning quiet=23-8 tz=Europe/Minsk\n"
        "/alerton <rule_id>\n"
        "/alertoff <rule_id>"
    )


@router.message(Command("add"))
async def cmd_add(message: Message, state: FSMContext, command: CommandObject) -> None:
    if message.from_user is None or message.chat is None:
        return

    args = (command.args or "").strip()
    if args:
        reply = await _create_watch_from_text(message, args)
        await message.answer(reply)
        await state.clear()
        return

    await state.set_state(AddWatchState.awaiting_input)
    await message.answer("Send validatorId, 0x-address, RPC URL, or a Monad validator link.")


@router.message(AddWatchState.awaiting_input)
async def on_add_watch_input(message: Message, state: FSMContext) -> None:
    if not message.text:
        await message.answer("Send a text identifier: validatorId, address, or URL.")
        return

    reply = await _create_watch_from_text(message, message.text)
    await message.answer(reply)
    await state.clear()


@router.message(Command("list"))
async def cmd_list(message: Message) -> None:
    if message.from_user is None or message.chat is None:
        return

    async with SessionLocal() as session:
        user = await get_or_create_user(session, message.from_user, message.chat)
        watches = await list_user_watches(session, user.id)
        if not watches:
            await message.answer("No watches yet. Use /add to create one.")
            return

        lines: list[str] = []
        for entity in watches:
            snapshot = await get_latest_snapshot(session, entity.id)
            lines.append(format_watch_line(entity, snapshot))
        await message.answer("\n".join(lines))


@router.message(Command("alerts"))
async def cmd_alerts(message: Message, command: CommandObject) -> None:
    if message.from_user is None or message.chat is None:
        return

    entity_id_raw = (command.args or "").strip()
    if not entity_id_raw:
        await message.answer("Pass watch id: /alerts <watch_id>")
        return

    try:
        entity_id = UUID(entity_id_raw)
    except ValueError:
        await message.answer("watch id must be a UUID.")
        return

    async with SessionLocal() as session:
        user = await get_or_create_user(session, message.from_user, message.chat)
        entity = await get_user_watch(session, user.id, entity_id)
        if entity is None:
            await message.answer("Watch not found.")
            return

        rules = await AlertRuleService().get_entity_rules(session, entity.id)
        if not rules:
            await message.answer("No alert rules for this watch yet.")
            return

        lines = [f"Alert rules for {entity.label or entity.id}:"]
        lines.append("Interactive rule cards are shown below.")
        lines.append("CLI editor is also available: /alertset <rule_id> ...")
        await message.answer("\n".join(lines))

        for rule in rules:
            await message.answer(
                _format_alert_rule_card(rule),
                reply_markup=build_alert_rule_keyboard(rule),
            )


@router.message(Command("alertset"))
async def cmd_alertset(message: Message, command: CommandObject) -> None:
    if message.from_user is None or message.chat is None:
        return

    args = (command.args or "").strip()
    if not args:
        await message.answer(
            "Use: /alertset <rule_id> on|off severity=warning cooldown=600 value=5 percent=10 minsev=warning quiet=23-8 tz=Europe/Minsk"
        )
        return

    async with SessionLocal() as session:
        user = await get_or_create_user(session, message.from_user, message.chat)
        first_token = args.split()[0]
        try:
            rule_id = UUID(first_token)
        except ValueError:
            await message.answer("The first argument must be rule_id in UUID format.")
            return

        rule_service = AlertRuleService()
        rule = await rule_service.get_rule_for_user(session, user_id=user.id, rule_id=rule_id)
        if rule is None:
            await message.answer("Alert rule not found.")
            return

        try:
            parsed = parse_alert_rule_edit(args, current_rule=rule)
        except ValueError as exc:
            await message.answer(str(exc))
            return

        updated = await rule_service.update_rule(session, rule=rule, patch=parsed.patch)
        threshold_bits: list[str] = []
        if updated.threshold_value_numeric is not None:
            threshold_bits.append(f"value>={updated.threshold_value_numeric}")
        if updated.threshold_percent_numeric is not None:
            threshold_bits.append(f"percent>={updated.threshold_percent_numeric}")
        if updated.config_json.get("minimum_event_severity"):
            threshold_bits.append(f"minsev={updated.config_json['minimum_event_severity']}")
        if updated.config_json.get("quiet_hours"):
            quiet = updated.config_json["quiet_hours"]
            threshold_bits.append(
                f"quiet={quiet.get('start_hour')}-{quiet.get('end_hour')}@{quiet.get('timezone', 'user')}"
            )
        summary = ", ".join(parsed.summary) if parsed.summary else "updated"
        extras = f"\nfilters: {' | '.join(threshold_bits)}" if threshold_bits else ""
        await message.answer(
            "Alert rule updated.\n"
            f"rule: {updated.id}\n"
            f"type: {updated.alert_type}\n"
            f"status: {'on' if updated.is_enabled else 'off'}\n"
            f"summary: {summary}{extras}"
        )


@router.message(Command("alerton"))
async def cmd_alerton(message: Message, command: CommandObject) -> None:
    await _toggle_alert_rule(message, command, enabled=True)


@router.message(Command("alertoff"))
async def cmd_alertoff(message: Message, command: CommandObject) -> None:
    await _toggle_alert_rule(message, command, enabled=False)


@router.callback_query(F.data.startswith("ar|"))
async def on_alert_rule_callback(callback: CallbackQuery) -> None:
    if callback.from_user is None or callback.message is None or callback.message.chat is None:
        await callback.answer()
        return

    parts = (callback.data or "").split("|", 3)
    if len(parts) != 4:
        await callback.answer("Invalid action.", show_alert=True)
        return

    _, action, rule_id_raw, value = parts
    try:
        rule_id = UUID(rule_id_raw)
    except ValueError:
        await callback.answer("Invalid rule id.", show_alert=True)
        return

    async with SessionLocal() as session:
        user = await get_or_create_user(session, callback.from_user, callback.message.chat)
        rule_service = AlertRuleService()
        rule = await rule_service.get_rule_for_user(session, user_id=user.id, rule_id=rule_id)
        if rule is None:
            await callback.answer("Alert rule not found.", show_alert=True)
            return

        try:
            patch = _patch_from_callback(action, value, user.timezone)
        except ValueError as exc:
            await callback.answer(str(exc), show_alert=True)
            return
        updated = await rule_service.update_rule(session, rule=rule, patch=patch)

        await callback.message.edit_text(
            _format_alert_rule_card(updated),
            reply_markup=build_alert_rule_keyboard(updated),
        )
    await callback.answer("Rule updated")


@router.message(Command("status"))
async def cmd_status(message: Message, command: CommandObject) -> None:
    if message.from_user is None or message.chat is None:
        return

    entity_id_raw = (command.args or "").strip()
    if not entity_id_raw:
        await message.answer("Pass watch id: /status <watch_id>")
        return

    try:
        entity_id = UUID(entity_id_raw)
    except ValueError:
        await message.answer("watch id must be a UUID.")
        return

    async with SessionLocal() as session:
        user = await get_or_create_user(session, message.from_user, message.chat)
        entity = await get_user_watch(session, user.id, entity_id)
        if entity is None:
            await message.answer("Watch not found.")
            return

        snapshot = await get_latest_snapshot(session, entity.id)
        event = await get_last_event(session, entity.id)
        summary = build_watch_summary(entity, snapshot, event)
        await message.answer(pretty_status_text(summary))


@router.message(Command("check"))
async def cmd_check(message: Message, command: CommandObject) -> None:
    if message.from_user is None or message.chat is None:
        return

    entity_id_raw = (command.args or "").strip()
    if not entity_id_raw:
        await message.answer("Pass watch id: /check <watch_id>")
        return

    try:
        entity_id = UUID(entity_id_raw)
    except ValueError:
        await message.answer("watch id must be a UUID.")
        return

    async with SessionLocal() as session:
        user = await get_or_create_user(session, message.from_user, message.chat)
        entity = await get_user_watch(session, user.id, entity_id)
        if entity is None:
            await message.answer("Watch not found.")
            return

        if entity.entity_type == EntityType.RPC.value:
            result = await RpcMonitorService().check_entity(session, entity)
            lines = [
                f"RPC check complete for {entity.label or entity.rpc_url}",
                f"Status: {result.status}",
                f"Events: {', '.join(result.events) if result.events else 'none'}",
                f"Block: {result.payload.get('block_number', 'n/a')}",
                f"Lag: {result.payload.get('lag_blocks', 'n/a')}",
                f"Version: {result.payload.get('client_version', 'n/a')}",
            ]
            await message.answer("\n".join(lines))
            return

        result = await StakingMonitorService().check_entity(session, entity)
        if entity.entity_type == EntityType.VALIDATOR.value:
            lines = [
                f"Validator check complete for {entity.label or entity.validator_id}",
                f"Status: {result['status']}",
                f"Events: {', '.join(result['events']) if result['events'] else 'none'}",
                f"Stake: {result['payload'].get('stake', 'n/a')}",
                f"Unclaimed rewards: {result['payload'].get('unclaimed_rewards', 'n/a')}",
                f"Sets: {result['payload'].get('sets', {})}",
            ]
        else:
            lines = [
                f"Delegator check complete for {entity.label or entity.address}",
                f"Status: {result['status']}",
                f"Events: {', '.join(result['events']) if result['events'] else 'none'}",
                f"Total staked: {result['payload'].get('total_staked', 'n/a')}",
                f"Claimable rewards: {result['payload'].get('total_rewards_claimable', 'n/a')}",
                f"Delegations: {len(result['payload'].get('delegations', []))}",
                f"Withdrawals: {len(result['payload'].get('withdrawals', []))}",
            ]
        await message.answer("\n".join(lines))


async def _create_watch_from_text(message: Message, raw_input: str) -> str:
    if message.from_user is None or message.chat is None:
        return "Could not identify the Telegram user."

    resolver = EntityResolver()
    try:
        candidate = resolver.resolve(raw_input, _default_network())
    except ValueError as exc:
        return str(exc)

    async with SessionLocal() as session:
        user = await get_or_create_user(session, message.from_user, message.chat)
        entity = await create_watch_from_candidate(session, user, candidate)

    identifier = entity.rpc_url or entity.address or f"validator #{int(entity.validator_id or 0)}"
    return (
        "Watch saved.\n"
        f"id: {entity.id}\n"
        f"type: {entity.entity_type}\n"
        f"target: {identifier}\n"
        "default alerts: created"
    )


async def _toggle_alert_rule(message: Message, command: CommandObject, *, enabled: bool) -> None:
    if message.from_user is None or message.chat is None:
        return

    rule_id_raw = (command.args or "").strip()
    if not rule_id_raw:
        await message.answer(f"Pass rule id: {'/alerton' if enabled else '/alertoff'} <rule_id>")
        return

    try:
        rule_id = UUID(rule_id_raw)
    except ValueError:
        await message.answer("rule id must be a UUID.")
        return

    async with SessionLocal() as session:
        user = await get_or_create_user(session, message.from_user, message.chat)
        rule_service = AlertRuleService()
        rule = await rule_service.get_rule_for_user(session, user_id=user.id, rule_id=rule_id)
        if rule is None:
            await message.answer("Alert rule not found.")
            return

        updated = await rule_service.update_rule(session, rule=rule, patch={"is_enabled": enabled})
        await message.answer(
            f"Alert rule {updated.id} is now {'on' if updated.is_enabled else 'off'}.\n"
            f"type: {updated.alert_type}"
        )


def _format_alert_rule_card(rule) -> str:
    quiet_hours = (rule.config_json or {}).get("quiet_hours")
    quiet_text = "off"
    if quiet_hours:
        quiet_text = (
            f"{quiet_hours.get('start_hour')}-{quiet_hours.get('end_hour')}"
            f" @ {quiet_hours.get('timezone', 'user')}"
        )

    minsev = (rule.config_json or {}).get("minimum_event_severity", "off")
    return (
        f"Rule: <code>{rule.id}</code>\n"
        f"Type: <code>{rule.alert_type}</code>\n"
        f"Enabled: <code>{'on' if rule.is_enabled else 'off'}</code>\n"
        f"Severity: <code>{rule.severity}</code>\n"
        f"Cooldown: <code>{rule.cooldown_seconds}s</code>\n"
        f"Value threshold: <code>{rule.threshold_value_numeric if rule.threshold_value_numeric is not None else 'off'}</code>\n"
        f"Percent threshold: <code>{rule.threshold_percent_numeric if rule.threshold_percent_numeric is not None else 'off'}</code>\n"
        f"Min severity: <code>{minsev}</code>\n"
        f"Quiet hours: <code>{quiet_text}</code>"
    )


def _patch_from_callback(action: str, value: str, user_timezone: str) -> dict:
    if action == "toggle":
        return {"is_enabled": value == "1"}
    if action == "sev":
        return {"severity": value}
    if action == "cd":
        return {"cooldown_seconds": int(value)}
    if action == "val":
        return {"threshold_value_numeric": None if value == "off" else Decimal(value)}
    if action == "pct":
        return {"threshold_percent_numeric": None if value == "off" else Decimal(value)}
    if action == "qh":
        if value == "off":
            return {"config_json": {"quiet_hours": None}}
        start_raw, end_raw = value.split("-", 1)
        return {
            "config_json": {
                "quiet_hours": {
                    "start_hour": int(start_raw),
                    "end_hour": int(end_raw),
                    "timezone": user_timezone,
                }
            }
        }
    raise ValueError(f"Unsupported callback action: {action}")
