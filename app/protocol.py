"""All shopping communication uses real NLIP SDK models, not a lookalike envelope."""
from nlip_sdk.nlip import NLIP_Message, NLIP_Factory, NLIP_SubMessage
from .errors import Problem

def message(text: str, token: str, task_id: str | None = None, operation: dict | None = None):
    result = NLIP_Factory.create_text(text)
    # SDK 0.1.3 uses legacy "authorization"; ECMA-430 reserves "authentication".
    result.add_submessage(NLIP_SubMessage(format="token", subformat="authentication", content=token))
    if task_id:
        result.add_conversation_token(task_id)
    if operation:
        result.add_json(operation)
    return result

def parts(msg: NLIP_Message):
    # Reject duplicate credentials and ambiguous commands rather than picking the first.
    all_parts = [msg] + (msg.submessages or [])
    def matching(fmt, subfmt):
        return [p.content for p in all_parts if p.format.lower() == fmt and p.subformat.lower() == subfmt]
    tokens = [p.content for p in all_parts if p.format.lower() == "token"
              and p.subformat.lower().startswith(("authentication", "authorization"))]
    conversations = [p.content for p in all_parts if p.format.lower() == "token"
                     and p.subformat.lower().startswith("conversation")]
    commands = matching("structured", "json")
    if len(tokens) != 1 or not isinstance(tokens[0], str):
        raise Problem(401, "invalid_token", "Exactly one authentication token is required.")
    if len(conversations) > 1 or len(commands) > 1:
        raise Problem(422, "ambiguous_message", "Send one task handle and one structured operation.")
    if conversations and not isinstance(conversations[0], str):
        raise Problem(422, "invalid_task", "The conversation handle must be a string.")
    if commands and not isinstance(commands[0], dict):
        raise Problem(422, "invalid_operation", "Structured operation content must be a JSON object.")
    return tokens[0], conversations[0] if conversations else None, commands[0] if commands else None

def response(text: str, data: dict, task_id: str | None = None):
    result = NLIP_Factory.create_text(text)
    result.add_json(data)
    if task_id:
        result.add_conversation_token(task_id)
    return result

def parse_envelope(data) -> NLIP_Message:
    """Normalize NLIP field names only; application JSON and opaque tokens stay exact."""
    from pydantic import ValidationError
    def normalize(part):
        if not isinstance(part, dict):
            raise ValueError('Expected an object')
        result = {}
        for key, value in part.items():
            name = key.lower()
            if name in result:
                raise ValueError('Ambiguous case-variant fields')
            result[name] = [normalize(child) for child in value] if name == 'submessages' and isinstance(value, list) else value
        return result
    try:
        return NLIP_Message.model_validate(normalize(data))
    except (ValueError, TypeError, ValidationError):
        raise Problem(422, 'invalid_envelope', 'Invalid NLIP message.') from None


def echo_tokens(request: NLIP_Message, reply: NLIP_Message):
    """Return peer tokens unchanged (ECMA-430 §6.2), not just SDK correlators."""
    for part in [request] + (request.submessages or []):
        if part.format.lower() != 'token':
            continue
        # A generated task token may already have the same conversation value.
        reply.submessages = [existing for existing in (reply.submessages or []) if not (
            existing.format.lower() == 'token' and existing.content == part.content and
            (existing.subformat.lower() == part.subformat.lower() or
             existing.subformat.lower().startswith('conversation') and part.subformat.lower().startswith('conversation')))]
        reply.add_submessage(NLIP_SubMessage.model_validate(part.model_dump(include={'format', 'subformat', 'content', 'label'})))
    return reply


def redacted(msg: NLIP_Message) -> dict:
    """Only the server-to-server exchange carries credentials; browser traces never do."""
    data = msg.model_dump(mode="json", exclude_none=True)
    for part in [data] + data.get('submessages', []):
        if part['format'].lower() == 'token' and not part['subformat'].lower().startswith('conversation'):
            part['content'] = '[REDACTED]'
    return data
