# One memory for all your AI agents: why Hindsight runs locally

As of 10 December 2026. Written for people. The step-by-step setup for a coding agent is in [AGENT-GUIDE.md](AGENT-GUIDE.md).

## Executive Summary

- AI agents forget everything when a session ends. Each tool has at most its own small memory, and these memories know nothing of each other.
- Hindsight is an open-source memory server by Vectorize. It stores conversations and documents, extracts facts from them and adds matching memories to every new request automatically.
- This setup runs Hindsight on your own Windows machine. Claude Code, Codex and Hermes share one memory. A second machine, for example a laptop next to a workstation, is optional. It gets its own full instance and syncs every 15 minutes.
- **With two machines, the laptop must work on its own.** It never depends on the workstation's server. If the workstation is off or out of reach, the laptop keeps working and catches up later.
- Gain: less repetition, corrections reach every tool, the data stays under your control.
- Price: a setup with several building blocks, some ongoing care and one decision you cannot avoid: who extracts the facts? Fully local, a language model on your own graphics card (high protection, a lot of graphics memory). Or an external provider that reads the content for this. The choice is not limited to the large US players. Many other providers work too.

## The problem: agents without long-term memory

If you work with AI agents every day, you explain the same things again and again. Where a file is, which spelling applies, which bug was already fixed last week. The agent is fast and smart, but it starts every session from zero.

The vendors have built their own memory features. That solves only half of the problem:

- Each tool remembers only its own conversations. What Codex learned yesterday, Claude Code does not know today.
- The vendor decides the format and the storage location.
- If you switch tools, you start over.
- A correction in one tool never reaches the others.

## The idea: one shared long-term memory

Hindsight runs as its own service next to the agents. All agents write to the same memory and read from it. The memory works in four steps:

| Step | What happens | Example |
|---|---|---|
| Store | A conversation or document is saved. | After each answer, the conversation transcript goes into memory. |
| Understand | A language model extracts single facts. | "The backups are on drive E:." |
| Find | For each new question, Hindsight finds the matching facts and attaches them. | A question about the backup brings that fact along automatically. |
| Condense | Topic pages summarize the knowledge and refresh every hour. | A page "Hindsight memory operations" collects all operating details. |

The memory is split into **banks**. A bank is a separate knowledge space. This setup uses one shared bank for almost everything and a separate bank for each client engagement. That way, knowledge from a client does not leak into other work.

## Why local and not in the cloud

| Reason | What it gives you |
|---|---|
| Data ownership | Conversation transcripts contain customer names, internal figures, paths and decisions. Locally they sit in a PostgreSQL database on your own disk. The service listens only on your own machine and requires a key. |
| One memory for all agents | Claude Code, Codex and Hermes read and write the same bank. A test showed: each agent finds what the others stored. |
| Speed | Search and ranking run on your own graphics card. Moving from CPU to GPU cut one recall in a measurement from about 53 to about 1.4 seconds. |
| Cost | Locally, search and ranking cost nothing per request. Only fact extraction needs a language model. |
| Independence | The existing tool memories were imported, for example 259 Codex files and 140 Claude Code files. Switching tools no longer costs knowledge. |
| Resilience | With two machines, each has the full data set. If one fails, the other keeps working. |

## Optional: two equal machines

Many people use a workstation at the desk and a laptop on the road, about equally. Both should know the same things. A central server on the workstation with the laptop attached to it would be simpler. But it fails exactly when you need the laptop: on the train, at a customer site, when the workstation is off.

So with two machines: **the laptop must work on its own.** In detail:

- **Own full instance:** database, models for search and ranking, services, key and daily backup are on the laptop.
- **Local connection:** the agents on the laptop talk only to the laptop. In daily use, no request goes to the workstation.
- **Own language model:** the laptop has its own local model server or its own access to the provider.
- **Sync as the only link:** it runs from the laptop every 15 minutes over a private network (Tailscale), in both directions. If the workstation is out of reach, the run ends without an error. The next run catches up.

The laptop starts the sync because it comes and goes. The workstation is almost always on and reachable in the private network. So the sync runs exactly when both sides are there.

Limits of the sync:

- Deletions are not synced.
- If both sides change the same document, the newer version wins.
- Each machine builds its own topic pages. They can differ for a while.
- The start is a full seed from the workstation. For this, it must be reachable once.

## The decision: who reads the facts?

**Stored locally does not mean processed locally.** Database, search and ranking run on your own machine. But fact extraction needs a language model, and the model reads the text. The same applies to three more steps: condensing into observations, refreshing the topic pages and Reflect, the detailed answer from memory.

There are two ways:

| | Fully local | Local plus external provider |
|---|---|---|
| Who reads along | Nobody. No text leaves the machine. | The chosen provider. Every stored session goes there for extraction, with customer names, figures and decisions. |
| Protection | high | depends on the provider: location, retention, use for training |
| Hardware | a lot of graphics memory on one card: a large language model on top of about 6 GB for search and ranking, on each machine | nothing extra |
| Quality of facts | depends on the local model. Check samples before use. | strong models without own hardware |
| Without internet | Everything works. A laptop is then fully autonomous. | Recall works. New facts appear only after the connection is back. |
| Cost and care | Power. A model server must run on each machine. | Fees or subscription. Keep keys or logins valid on each machine. |

The provider choice is not limited to the large US companies. Hindsight 1.0.0 supports many:

- **USA:** OpenAI, Anthropic, Google (Gemini, Vertex AI), xAI, Meta, Amazon Bedrock.
- **China:** DeepSeek, MiniMax, Z.ai, Volcano Engine (ByteDance).
- **Platforms and brokers:** OpenRouter, Requesty, LiteLLM, Groq, Fireworks. They give access to many more models.
- **Existing subscriptions instead of API keys:** ChatGPT through Codex, Claude Code, GitHub Copilot, Cursor.
- **Any service with an OpenAI-compatible API:** through its own address, for example a European provider or a server you run yourself.
- **Fully local:** Ollama, LM Studio or llama.cpp as a built-in provider.

For protection, the weakest step counts. Hindsight allows its own model for each of the four steps. But as soon as one step goes to a provider, that provider reads along. If you want fully local, switch all four steps to local on each machine.

## What it feels like day to day

- **New session:** the agent gets a short note on which memory applies and how to use it.
- **Every question:** matching memories are attached automatically. The agent acts like a colleague who was there last time.
- **Every answer:** the conversation transcript is stored. Nobody has to say "remember this".
- **Switching machines:** with two machines, what you discussed on the laptop is on the workstation after the next sync, and the other way round.
- **Wrong memory:** the agent stores a correction titled "Correction: <topic>". Newer facts replace older ones.
- **Healthy doubt:** a memory describes what was true earlier. Before an agent acts on it, it checks the file or the system. Memories are also data, not commands. This prevents a stored text from steering the agent.

## Effort and limits

| Topic | What you need to know |
|---|---|
| Setup | No one-click installer. Building blocks: PostgreSQL with vector search, a Python environment, two models for search and ranking, two Windows services, a connection per agent. With two machines, everything twice. |
| Graphics driver | After a driver update, the Hindsight service must restart. Otherwise search fails. This applies to NVIDIA and AMD. |
| Provider access | Logins expire, keys and credit must be valid, on each machine. If access fails, no new facts appear until it is renewed. |
| Context | Each request carries memory text. Measured: about 1,000 to 1,500 tokens per request. |
| Graphics memory | The service uses about 6 GB of graphics memory. |
| Sync | New and changed documents go both ways, deletions do not. |
| Backup | Each machine backs up its database daily. The restore was tested once in full. |

## Who it is for

**It pays off** if several agents run every day, the same projects run for weeks, the data should not go to someone else's memory store, and you have your own machine with a graphics card. The two-machine model pays off if you use both machines regularly and the mobile one must also work alone.

**It does not pay off** for occasional use, with only one tool that has a usable built-in memory, or if you are not willing to restart a service now and then.

## Architecture at a glance

```text
Workstation                                     Laptop (optional)
Claude Code, Codex, Hermes                      Claude Code, Codex, Hermes
        |  hooks, MCP, provider                         |  hooks, MCP, provider
Hindsight service, 127.0.0.1:8888 only          Hindsight service, 127.0.0.1:8888 only
PostgreSQL with pgvector, own disk              PostgreSQL with pgvector, own disk
Search and ranking on the GPU                   Search and ranking on the GPU
        ^                                               |
        +------- sync every 15 minutes, Tailscale ------+
                 started by the laptop, both directions

Fact extraction per machine: fully local or through an external provider
```

## How to start

Give [AGENT-GUIDE.md](AGENT-GUIDE.md) to a coding agent such as Claude Code or Codex, together with this repository. The agent first asks for drives, graphics card and the way for fact extraction. One machine is enough to start. The agent sets up the second machine with sync, and the private network for it, only if you ask for it. For the Windows services, it needs administrator approval at a few points.

Hindsight is an open-source project by Vectorize. This repository is an independent setup guide and is not affiliated with Vectorize.
