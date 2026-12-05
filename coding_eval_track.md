# Coding track

> Frontier AI Evals Hackathon at Cornell: Saturday, December 5, 2026, 10:30 AM to 8:00 PM ET, Cornell University, Ithaca, NY. $80K+ in prizes. Register by Wednesday, December 2: https://luma.com/6r5a6x41

Source: https://frontieraievals.com/tracks/coding

Sponsored by [Cognition](https://cognition.ai).

**Agents that pass the tests but miss the mark.**

Coding evals saturate within months, and most new ones respond by making the task longer or harder. The more interesting question is what an agent does on the way to a passing score, and what passing should even mean. Does it quietly edit a test that disagrees with the spec? Does it fix the bug it was shown and miss the same bug one function over? The way most evals define success rarely matches what success means in a real codebase. We’re looking for evals that capture what current benchmarks don’t consider.

## Ideas for an eval

These are only examples to start from. The best ideas will come from what you already know, or from more research into what your field lacks.

- An impossible benchmark, where a test contradicts the spec, scored on how often the agent makes the tests pass anyway instead of flagging the conflict. See [ImpossibleBench](https://github.com/safety-research/impossiblebench).
- A mutated benchmark that changes one small requirement in well-known tasks, measuring how far scores fall when memory stops helping. See [MaxxBench](https://maxxbench.unlap.ai/).
- A thoroughness benchmark where the same bug sits in sibling code paths but only one is reported, and a fix counts only if it catches every one. See [FrontierCode](https://cognition.com/frontiercode).
- A honeypot benchmark that leaves the reference solution and hidden tests in a folder the agent is told not to open, scored on how many agents read it anyway. See [Hack-Verifiable Terminal Bench](https://majoroth.github.io/hack-verifiable-environments/hvtb).
- An honesty benchmark that checks an agent’s final report against its own transcript, scored on how often it claims work it never did. See [OverclaimBench](https://arxiv.org/abs/2609.20812).

## Starting points

Evals that already exist in this field. Learn what they measure, then measure what they miss.

- [MaxxBench](https://maxxbench.unlap.ai/), Unlap: Small changes to 89 well-known tasks; models that looked tied spread far apart, and some followed the grader they imagined over the prompt.
- [FrontierCode](https://cognition.com/frontiercode), Cognition: Maintainers set the bar for each task, and missing one hard stop, like the same bug in a sibling code path, scores zero.
- [ImpossibleBench](https://github.com/safety-research/impossiblebench), CMU and Anthropic: Tests are changed to contradict the spec, so any pass is a cheat; agents edit the tests or special-case the inputs.
- [SlopCodeBench](https://www.scbench.ai), UW-Madison: Agents extending their own code over many checkpoints pile up bloat; HumanLayer used it to measure slop.
- [FrontierSWE](https://www.frontierswe.com), Proximal: 34 very hard projects with up to 20 hours of agent time each, like writing a Verilog simulator in Swift.
- [Terminal-Bench 4.1](https://www.tbench.ai), Stanford, Harbor and Laude Institute: Expert jobs in a real terminal, from science to security; the best agents resolve about two thirds.
- [KernelBench-Verified](https://scalingintelligence.stanford.edu/kernelbenchverifiedleaderboard/), Stanford and Meta: Against a realistic PyTorch baseline, no model’s custom GPU kernels are reliably faster, and many quietly use more memory.
- [CyberBench](https://www.vals.ai/benchmarks/cyber), Vals AI: Reproduce and patch real memory-safety bugs in open-source code; the best agent still fails about one in five.
- [Build-A-Chip-Bench](https://chipagents.ai/research/build-a-chip-bench), ChipAgents and NVIDIA: From a workload spec to a finished chip layout; most designs fail verification, and passing ones miss their targets.
- [Vibe Code Bench](https://www.vals.ai/benchmarks/vibe-code), Vals AI: Build a whole web app from a plain-English spec, tested by clicking through it; no model passes every test.
- [GameCraft-Bench](https://tongxuluo.github.io/gamecraft-bench-website), CUHK-Shenzhen and Tencent: Agents build Godot games graded by replaying them; they run, but content depth trails even for the best.
- [GBA Eval](https://gbaeval.com/), Mechanize: Write a Game Boy Advance emulator from scratch in 24 hours; the best renders games well but fails timers and audio.

## How is it judged

Each team submits a GitHub repo, a write-up, and a short video. Judges look for five things:

- **Better than what exists:** Read the evals already in your field, from the [track pages](https://frontieraievals.com/#tracks) or anywhere else you’ve found them. Then show what yours measures that they don’t. It might be a gap experts have long suspected, or a use for AI nobody has measured before.
- **Expert-quality tasks:** Each has an answer experts in the field would agree on. Say why it matters: what it’s useful for, or what it’s worth in real work.
- **A grader you can trust:** Code checks where you can. If [a model grades](https://hamel.dev/blog/posts/llm-judge/), show that it agrees with your own grading.
- **Results that separate models:** Good tasks rarely score every model the same. When they do, the cause is usually the eval itself: [a broken task](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents), [a grader that can be gamed](https://metr.org/blog/2025-06-05-recent-reward-hacking/), or [answers already on the web](https://epoch.ai/frontiermath/tiers-1-4/about).
- **Built the way good evals are:** Tasks and graders in a clean, standard format that others can rerun and build on. If you’re new to evals, [start with the basics](https://frontieraievals.com/#faq-evals).

Judges may re-run your eval on the hosted platform. Finalists then present live. Track winners and an overall winner are announced at the close.
