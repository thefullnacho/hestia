"""Validation and conservative receipts at the model/tool boundary."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import re

MUTATIONS = {
    'home': {'turn_on', 'turn_off', 'toggle'},
    'records': {'remember', 'log', 'birth', 'harvest', 'relate', 'pause', 'resume'},
    'memory': {'write'}, 'recipe': {'save', 'import_url'}, 'media': {'add'},
    'reminder': {'create', 'cancel'}, 'shopping': {'add', 'remove', 'clear'},
    'calendar': {'add', 'change', 'cancel', 'undo', 'add_person', 'follow'}, 'goals': {'propose', 'done'},
    'inventory': {'add', 'use', 'count', 'move'},
    'doc': {'propose'},
}
REQUIRED = {
    ('home', 'turn_on'): ('entity_id',), ('home', 'turn_off'): ('entity_id',),
    ('home', 'toggle'): ('entity_id',),
    ('records', 'remember'): ('name', 'kind'), ('records', 'birth'): ('name',),
    ('records', 'harvest'): ('bed', 'crop', 'qty'), ('records', 'entity'): ('name',),
    ('records', 'relate'): ('name', 'rel', 'to'),
    ('records', 'pause'): ('name',), ('records', 'resume'): ('name',),
    ('memory', 'write'): ('content',), ('memory', 'recall'): ('content',),
    ('recipe', 'save'): ('name', 'content'), ('recipe', 'lookup'): ('name',), ('recipe', 'import_url'): ('url',),
    ('reminder', 'create'): ('when',), ('reminder', 'cancel'): ('id',),
    ('shopping', 'add'): ('items',), ('shopping', 'remove'): ('items',),
    ('calendar', 'add'): ('title', 'when'), ('calendar', 'add_person'): ('name',),
    ('goals', 'propose'): ('title', 'steps'), ('goals', 'done'): ('step',), ('goals', 'show'): ('goal',),
    ('search', 'search'): ('query',), ('search', 'fetch'): ('url',),
    ('inventory', 'add'): ('item',), ('inventory', 'use'): ('item',),
    ('inventory', 'count'): ('item', 'amount'), ('inventory', 'move'): ('item', 'location'),
    ('inventory', 'find'): ('item',),
}


def mutation(name, args):
    return isinstance(args, dict) and args.get('action', args.get('op')) in MUTATIONS.get(name, set())


def validate(name, args, schemas):
    """Validate the advertised schema subset, with strict JSON types and action fields."""
    schema = next((s['function']['parameters'] for s in schemas
                   if s['function']['name'] == name), None)
    if schema is None:
        return f"Error: tool '{name}' is not allowed for this request."
    if not isinstance(args, dict):
        return 'Error: tool arguments must be a JSON object.'
    try:
        if len(json.dumps(args, allow_nan=False).encode()) > 32768:
            return 'Error: tool arguments exceed the size limit.'
    except (TypeError, ValueError, RecursionError):
        return 'Error: arguments must contain finite JSON values.'

    def check(value, spec, path):
        kind = spec.get('type')
        if isinstance(kind, list):
            errors = [check(value, {**spec, 'type': alternative}, path) for alternative in kind]
            return None if None in errors else f'{path} must match one of {kind}'
        types = {'null': type(None), 'object': dict, 'array': list, 'string': str, 'integer': int,
                 'number': (int, float), 'boolean': bool}
        if kind in types and (not isinstance(value, types[kind]) or
                              (kind in ('integer', 'number') and isinstance(value, bool))):
            return f'{path} must be {kind}'
        if 'enum' in spec and value not in spec['enum']:
            return f'{path} must be one of {spec["enum"]}'
        if kind == 'object':
            props = spec.get('properties')
            for key in spec.get('required', []):
                if key not in value:
                    return f'{path}.{key} is required'
            for key, child in value.items():
                if props is not None and key not in props:
                    return f'{path}.{key} is not recognized'
                if props and (err := check(child, props[key], f'{path}.{key}')):
                    return err
        if kind == 'array':
            if len(value) > 100:
                return f'{path} has too many items'
            for child in value:
                if err := check(child, spec.get('items', {}), path):
                    return err
        return None

    if err := check(args, schema, name):
        return f'Error: bad arguments for {name}: {err}'
    action = args.get('action', args.get('op'))
    for key in REQUIRED.get((name, action), ()):
        if key not in args or args[key] is None or (isinstance(args[key], str) and not args[key].strip()):
            return f'Error: {name}.{action} requires {"quantity (qty)" if key == "qty" else key}.'
    if name == 'records' and action == 'log' and not (args.get('did') or args.get('detail')):
        return 'Error: records.log requires did or detail; an empty event is not recorded.'
    if (name == 'records' and action == 'harvest'
            and isinstance(args['qty'], (int, float)) and args['qty'] <= 0):
        return 'Error: harvest quantity must be positive.'
    if name == 'home' and action != 'get_state':
        if not re.fullmatch(r'light\.[a-z0-9_]+', args['entity_id']):
            return 'Error: home mutations require one exact light entity_id.'
        if 'brightness_pct' in args and not 0 <= args['brightness_pct'] <= 100:
            return 'Error: brightness_pct must be between 0 and 100.'
    return None


@dataclass(frozen=True)
class ToolResult:
    status: str
    data: str
    operation_id: str = ''
    error_code: str = ''
    retryable: bool = False

    def message(self):
        return json.dumps(asdict(self), ensure_ascii=False)


def receipt(name, args, text, outcome='ok', operation_id=''):
    """Legacy tools return prose. Only recognized write acknowledgements prove success.

    Unknown backend failures may occur after a remote commit. Never label those safely
    retryable. New tools should eventually return ToolResult directly.
    """
    text = str(text)
    if outcome == 'capacity':
        return ToolResult('failed', text, operation_id, 'capacity', True)
    if outcome != 'ok' or text.startswith('Operation outcome unknown'):
        return ToolResult('unknown', text, operation_id, 'outcome_unknown')
    if not mutation(name, args):
        failed = text.startswith(('Error', 'Shopping list backend error', 'Calendar backend error', 'Home Assistant returned'))
        return ToolResult('failed' if failed else 'succeeded', text, operation_id,
                          'backend_error' if failed else '', failed)
    success = {
        'records': ('Remembered ', 'Logged ', 'Recorded puppy ', 'Linked ',
                    'Paused ', 'Resumed ', 'Already '),
        'memory': ('Remembered ',), 'recipe': ('Drafted ',),
        'reminder': ('Reminder #', 'Reminder cancelled.'),
        'shopping': ('Added to ', 'Already on it:', 'Took off ', 'Cleared '),
        'calendar': ('Added to the calendar:', 'Changed ', 'Cancelled ', 'Undid ', 'Added person ', 'Following: '),
        'goals': ('Drafted goal ', 'Marked done: ', 'Already done: '),
        'home': ('Done ', 'Sent '), 'media': ('Added ', 'Queued ', 'Already '),
        'inventory': ('Logged ', 'Noted: '),
        'doc': ('Proposed house doc ',),
    }
    if (text.startswith(success.get(name, ())) or
            (name == 'media' and 'is already in the library' in text and 'search' in text)):
        return ToolResult('succeeded', text, operation_id)
    # These paths reject before dispatch or before their store write.
    if name in ('reminder', 'calendar') and text.startswith(("I couldn't read", 'No pending reminder', 'Which reminder')):
        return ToolResult('failed', text, operation_id, 'invalid_target_or_time')
    # The calendar resolves its target and every date before it writes: a question, a refusal or
    # an unknown name stored nothing (calendar_store writes in one transaction or not at all).
    if name == 'calendar' and text.startswith(('Which ', "I don't have", 'Nothing on the calendar matches',
                                               "Couldn't undo", 'Error', 'What should', 'Only the time',
                                               'The repeat ', 'Who should', 'Whose events')) or (
            name == 'calendar' and re.match(r"^.{1,120} (?:repeats \(|has nothing coming up)", text)):
        return ToolResult('failed', text, operation_id, 'invalid_target_or_time')
    if (name == 'records' and args.get('action') in ('pause', 'resume')
            and text.startswith(('Which one', 'Not found', "Error: couldn't read", 'Error: pause', 'Error: resume'))):
        # The name and the end date are both settled before the one write.
        return ToolResult('failed', text, operation_id, 'invalid_target_or_time')
    if name == 'goals' and text.startswith(('Error', 'No open goal step', 'Which step')):
        return ToolResult('failed', text, operation_id, 'invalid_target_or_time')
    if name == 'doc' and text.startswith('Error'):
        # docs_store checks everything before its insert: a refusal stored nothing.
        return ToolResult('failed', text, operation_id, 'invalid_arguments')
    return ToolResult('unknown', text, operation_id, 'unverified_write')


_WRAPPED_CALL = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.S)


def read_call_from_text(text, schemas):
    """Recognize only a complete JSON read-call object from a native-parser miss.

    Never recover a mutation from prose. Writes require a native or schema-constrained
    call. Explanations, markdown and objects with extra keys are ordinary answer text.
    A call wrapped in <tool_call> tags (Inkling 2 Mini writes these beside prose when the
    server's parser misses them) is read from its first block, under the same rules.
    """
    if not isinstance(text, str) or len(text) > 32768:
        return None
    if wrapped := _WRAPPED_CALL.search(text):
        text = wrapped.group(1)
    try:
        obj = json.loads(text)
    except (ValueError, RecursionError):
        return None
    if not isinstance(obj, dict) or set(obj) != {'name', 'arguments'}:
        return None
    name, args = obj['name'], obj['arguments']
    if not isinstance(name, str) or validate(name, args, schemas) or mutation(name, args):
        return None
    return {'function': {'name': name, 'arguments': args}}
