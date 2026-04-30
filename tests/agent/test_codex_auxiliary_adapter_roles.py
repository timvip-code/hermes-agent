from types import SimpleNamespace

from agent.auxiliary_client import _CodexCompletionsAdapter


class _FakeStream:
    def __init__(self, owner):
        self._owner = owner

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def __iter__(self):
        return iter(())

    def get_final_response(self):
        return SimpleNamespace(
            output=[
                SimpleNamespace(
                    type="message",
                    content=[SimpleNamespace(type="output_text", text="ok")],
                )
            ],
            usage=None,
        )


class _FakeResponses:
    def __init__(self):
        self.kwargs = None

    def stream(self, **kwargs):
        self.kwargs = kwargs
        return _FakeStream(self)


class _FakeClient:
    def __init__(self):
        self.responses = _FakeResponses()


def test_codex_adapter_folds_tool_messages_into_user_input():
    client = _FakeClient()
    adapter = _CodexCompletionsAdapter(client, "gpt-5.5")

    adapter.create(
        messages=[
            {"role": "system", "content": "be useful"},
            {"role": "tool", "content": "tool output", "tool_call_id": "call-1"},
        ]
    )

    sent = client.responses.kwargs["input"]
    assert sent == [{"role": "user", "content": "[Tool result: tool output]"}]
