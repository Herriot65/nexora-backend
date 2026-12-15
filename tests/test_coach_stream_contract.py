"""Exercise the actual SSE transport contract to diagnose the legacy POST mocks."""
import json
from unittest.mock import patch

import httpx
import pytest

from core.coach import generate_reply
from tests.factories import JournalFactory


@pytest.mark.django_db
def test_coach_uses_streaming_transport_and_delivers_deltas(settings):
    settings.COACH_PROVIDER = "openai"
    settings.COACH_MODEL = "gpt-4.1-mini"
    settings.COACH_API_KEY = "isolated-test-key"
    journal = JournalFactory()
    requests = []
    events = []

    def provider(request):
        payload = json.loads(request.content)
        requests.append(payload)
        assert payload["stream"] is True
        chunks = [json.dumps({"choices": [{"delta": {"content": piece}}]})
                  for piece in ("Hello. ", "What would you like to work on?")]
        return httpx.Response(200, headers={"content-type": "text/event-stream"},
                              text="".join(f"data: {chunk}\n\n" for chunk in chunks) + "data: [DONE]\n\n")

    isolated_client = httpx.Client(transport=httpx.MockTransport(provider))
    with patch("core.coach.httpx.Client", return_value=isolated_client):
        result = generate_reply(journal, "Hello", {"timezone": "UTC"}, on_delta=events.append)
    assert result["output"] == "Hello. What would you like to work on?"
    assert result["evidence"] == []
    assert len(requests) == 1
    assert "".join(event["text"] for event in events if event["type"] == "delta") == result["output"]


@pytest.mark.django_db
@pytest.mark.parametrize('body',[
    'data: {"choices":[{"delta":{"content":"Partial unverified response"}}]}\n\n',
    'data: not-json\n\ndata: [DONE]\n\n',
    'data: {"choices":[{"delta":null}]}\n\ndata: [DONE]\n\n',
    'data: {"choices":[{"delta":{"tool_calls":["bad"]}}]}\n\ndata: [DONE]\n\n',
    'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":null}]}}]}\n\ndata: [DONE]\n\n',
    'data: {"choices":[]}\n\ndata: [DONE]\n\n',
])
def test_incomplete_or_malformed_stream_is_not_a_success(settings,body):
    from core.coach import CoachUnavailable
    settings.COACH_API_KEY='isolated-key'
    client=httpx.Client(transport=httpx.MockTransport(lambda request:httpx.Response(200,text=body)))
    with patch('core.coach.httpx.Client',return_value=client):
        with pytest.raises(CoachUnavailable):
            generate_reply(JournalFactory(),'Hello',{})


@pytest.mark.django_db
def test_interrupted_stream_never_retries_partial_output(settings):
    from core.coach import CoachUnavailable
    settings.COACH_API_KEY='isolated-key'
    calls=[]
    class Interrupted(httpx.SyncByteStream):
        def __iter__(self):
            yield b'data: {"choices":[{"delta":{"content":"Partial"}}]}\n\n'
            raise httpx.ReadError('private transport diagnostics')
    def provider(request):
        calls.append(request)
        return httpx.Response(200,stream=Interrupted())
    client=httpx.Client(transport=httpx.MockTransport(provider));events=[]
    with patch('core.coach.httpx.Client',return_value=client):
        with pytest.raises(CoachUnavailable) as failure:
            generate_reply(JournalFactory(),'Hello',{},on_delta=events.append)
    assert events==[{'type':'delta','text':'Partial'}]
    assert len(calls)==1
    assert 'private transport diagnostics' not in str(failure.value)


@pytest.mark.django_db
def test_stream_terminal_finish_event_can_complete_without_done_marker(settings):
    settings.COACH_API_KEY='isolated-key'
    body='data: {"choices":[{"delta":{"content":"Hello"},"finish_reason":"stop"}]}\n\n'
    client=httpx.Client(transport=httpx.MockTransport(lambda request:httpx.Response(200,text=body)))
    with patch('core.coach.httpx.Client',return_value=client):
        assert generate_reply(JournalFactory(),'Hi',{})['output']=='Hello'


@pytest.mark.django_db
def test_provider_cancellation_stops_deltas_and_followup_requests(settings):
    from core.coach import CoachUnavailable
    settings.COACH_API_KEY='isolated-key'
    cancelled=False
    events=[]
    def on_delta(event):
        nonlocal cancelled
        events.append(event)
        cancelled=True
    body='data: {"choices":[{"delta":{"content":"First"}}]}\n\ndata: {"choices":[{"delta":{"content":"Second"}}]}\n\ndata: [DONE]\n\n'
    calls=[]
    def provider(request):
        calls.append(request)
        return httpx.Response(200,text=body)
    client=httpx.Client(transport=httpx.MockTransport(provider))
    with patch('core.coach.httpx.Client',return_value=client):
        with pytest.raises(CoachUnavailable) as failure:
            generate_reply(JournalFactory(),'Hi',{},on_delta=on_delta,should_cancel=lambda:cancelled)
    assert failure.value.code=='coach_cancelled'
    assert events==[{'type':'delta','text':'First'}]
    assert len(calls)==1


@pytest.mark.django_db(transaction=True)
def test_disconnected_browser_signals_worker_cancellation():
    from threading import Event
    import time
    from rest_framework.test import APIClient
    finished=Event()
    journal=JournalFactory();client=APIClient();client.force_authenticate(journal.user)
    def generate(*args,on_delta,should_cancel,**kwargs):
        on_delta({'type':'delta','text':'Hello'})
        for _ in range(200):
            if should_cancel():
                finished.set()
                return {'output':'cancelled'}
            time.sleep(.005)
        raise AssertionError('Disconnected stream did not cancel its worker')
    with patch('core.coach_api.generate_reply',side_effect=generate):
        response=client.post(f'/api/journals/{journal.pk}/coach/chat/stream/',{'instructions':'Hi'},format='json')
        assert response.status_code==200
        assert response['Content-Type']=='text/event-stream'
        assert b'Hello' in next(iter(response.streaming_content))
        response.close()
        assert finished.wait(2)
