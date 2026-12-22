# AuraVox-31B

An open text model for voice agents. It sits between speech-to-text and text-to-speech, so it has to start answering fast, call the right tool, and say things that sound fine out loud.

The weights are not out yet, and there are no scores yet either. What is here is the test the model has to pass:

- [`voice-tools-bench`](voice-tools-bench): 536 tool calling cases, 170 tools, 19 kinds of voice agent. It runs on any model behind a `/chat/completions` endpoint.

```
cd voice-tools-bench
python -m vtb run --model my-model --base-url http://localhost:8000/v1
```

The license is Apache 2.0.
