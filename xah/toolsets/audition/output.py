from corio import Constants, strings
from pydantic import JsonValue

from xah.toolsets.audition.controller import json_value
from xah.toolsets.base.output import Output


class AuditionOutput(Output):
    result: JsonValue
    outcome: str
    details: str

    @property
    def serialized_text(self):
        return json_value.dump_json(self.result).decode()

    @property
    def agent(self):
        return self.serialized_text

    @property
    def title(self):
        return f'{self.request.input.title} {Constants.ARROW_RIGHT} {self.outcome}'

    @property
    def content(self):
        text = strings.truncate_mid(self.details, 4000, flatten_text=False)
        return [self.content_block(self.code_block(text, language='text'))]

    @staticmethod
    def evidence(result) -> str:
        return strings.trim(f"""
            Workspace: {result['workspace']}
            Transcript: {result['transcript']}
        """)

    @staticmethod
    def settings(options):
        lines = [f'{key}: {option["current"]}' for key, option in options.items()]
        return '\n'.join(lines)

    @staticmethod
    def conversation(turn):
        lines = [f'Turn {turn["turn"]} · {turn["status"]}', f'User: {turn["message"]}']
        if turn['assistant']:
            lines.append(f'Assistant: {turn["assistant"]}')
        if turn['error']:
            lines.append(turn['error'])
        return '\n'.join(lines)

    @classmethod
    def summary(cls, result):
        turn = result['selected']
        outcome = result['status']
        lines = []
        if turn:
            outcome = f'Turn {turn["turn"]} · {turn["status"]}'
            lines.append(cls.conversation(turn))
        if result['pending']:
            outcome = 'Awaiting permission'
        for key, request in result['pending'].items():
            title = request['call'].get('title', '')
            options = [option['option_id'] for option in request['options']]
            choices = ', '.join(options)
            lines.append(f'#{key} {title} · {choices}')
        if result['queued']:
            lines.append(f'Queued turns: {result["queued"]}')
        for tool in result['tools']:
            name = tool['title'] or tool['id']
            lines.append(f'{name} · {tool["status"]}')
        lines.append(f'Workspace: {result["workspace"]}')
        details = '\n'.join(lines)
        return cls(result=result, outcome=outcome, details=details)
