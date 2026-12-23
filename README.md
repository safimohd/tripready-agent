# TripReady Agent

A working AI agent prototype for trip organisers. It keeps every seat paid and filled until the trip leaves.

The organiser sees every trip on one dashboard. Each trip has its own summary, messages, travellers and money.

A traveller sends a messy WhatsApp message. The agent reads it, looks up the booking, then asks one question or suggests a plan. The organiser approves, changes or rejects it.

- `engine/agent.py`: the AI loop and its tools. None of the tools can move money.
- `engine/world.py`: made-up trip data, fixed money rules, and the checker every plan must pass.
- `engine/ai.py`: finds a model that works with the key.
- `app.py`: the screens.

## Run

    pip install -r requirements.txt
    streamlit run app.py

Add `OPENAI_API_KEY` or `TOGETHER_API_KEY` in Streamlit Secrets for live AI. Add `OPENAI_MODEL` to choose the model. Without a key, saved examples run and the screen says so.

Tests: `PYTHONPATH=. pytest tests`

Travellers, trips and payments are made up. Razorpay actions are simulated. This is not a Razorpay product.
