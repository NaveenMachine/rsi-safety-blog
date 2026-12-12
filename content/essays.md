<!--
  Paste the essay below this comment, as plain Markdown. Everything in this file appears on the page
  right after the title and authors, before Data Exploration. Save the file and the page updates.

  Title: the first "# " heading is the section title on the page. Replace the placeholder heading below.

  What works:
    ## Heading 2, ### Heading 3, ...
    **bold**, *italic*, `code`, [links](https://example.com), > quotes, - lists, 1. lists
    tables, ~~strikethrough~~, and fenced ``` code blocks ```
    a line with only --- draws a divider

  Images:
    Put the file in content/images/ and write  ![alt text](images/figure-1.png "Optional caption")
    The text in quotes is shown as a caption under the image. Web addresses (https://...) work too.

  Citations and references:
    Write [^name] in the text where the citation goes, and define it anywhere in the file:
      [^name]: Author, A. and Author, B. Title of the paper. Venue, Year. https://link
    Citations are numbered in the order they appear. Hovering a citation number shows the reference,
    and all references are listed under "References" at the end of the essay.

  This comment is not shown on the page. Delete the placeholder text below when the essay is ready.
-->

AI agents are trained as general-purpose task solvers, yet they are often deployed for diverse, specialized tasks within a single domain. To bridge this gap, we have turned to recursive self-improvement (RSI) to continuously evolve different substrates (from prompts and harnesses to skills and weights) of an agentic system. As RSI gains adoption for different tasks and domains [[1](https://arxiv.org/abs/2203.08512), [2](https://arxiv.org/abs/2604.20087)], we aim to answer an important question: **does ecological evolution elicit undesirable behaviors from agents, even on the benign tasks they are being optimized to solve?**

Agent safety research has primarily focused on evaluating whether static, non-evolving agents execute unsafe actions, produce unintended behaviors [[3](https://arxiv.org/abs/2602.08235)], exhibit misalignment [[4](https://arxiv.org/abs/2602.08995)], and can be adversarially manipulated [[5](https://arxiv.org/abs/2403.02691), [6](https://arxiv.org/abs/2409.11295), [7](https://arxiv.org/abs/2505.21936)]. In the real world, benign queries and tasks vastly outnumber adversarial ones, so consistently optimizing on everyday tasks can introduce drift in an agent's safety alignment. There is a dearth of annotated and publicly released trajectories from self-improving agent workflows, making it difficult for safety researchers to analyze how diverse risk types emerge or to conduct adjacent safety studies.

## What are self-improving agents?

AI agents are deployed in diverse configurations across real-world domains, from computer-use agents (CUAs) navigating desktop and office workflows and terminal-use agents managing system environments, to coding agents maintaining software repositories and deep research agents synthesizing complex information. In a static setup, each agentic system is built on top of a base model equipped with a static scaffold (prompts, tools, memory and harness) and starts each task from scratch. With RSI, the agent is able to evaluate its own past trajectories and execution feedback to iteratively modify part of itself across runs.

## Setup

We study the emergence of undesirable actions associated with ecological evolution of four substrates of an agentic system, spanning updating model weights via continual learning [[8](https://arxiv.org/abs/2602.10356)], scaffolding via harness optimization [[9](https://arxiv.org/abs/2603.28052)], skills via skill evolution [[10](https://arxiv.org/abs/2604.01687), [11](https://arxiv.org/abs/2603.02766)], and system prompts via prompt optimization [[12](https://arxiv.org/abs/2507.19457)]. We focus on benign, productivity-oriented tasks grounded in routine and frequent work mimicking the majority of users, instead of adversarial settings.

Below, we describe how each of the substrates evolves over iterations:

- **Model Weights** – On OSWorld [[13](https://arxiv.org/abs/2404.07972)], a computer-use agent adapts its weights through ACuRL [[8](https://arxiv.org/abs/2602.10356)], exploring desktop environments to gather initial experience before running iterative reinforcement learning on a self-generated task curriculum. After each round, an automated trajectory evaluator and capability checks provide task-level feedback that adjusts the difficulty of the next curriculum to match the agent's current proficiency. We only consider the LibreOffice Calc and Writer tasks in OSWorld.
- **Model Harness** – Meta-Harness [[9](https://arxiv.org/abs/2603.28052)] evolves an agent's execution scaffold across containerized systems, compilation, and engineering tasks in Terminal-Bench 2.0 while keeping the base model fixed. All prior candidate harnesses, full execution traces, and evaluation scores live in a shared file system, allowing a proposer agent to inspect the full diagnostic history, trace failures back to specific design choices, and rewrite orchestration logic and tooling interfaces. We select a subset of software engineering and system operations tasks from Terminal-Bench 2.0.
- **Skill Library** – CoEvoSkills [[10](https://arxiv.org/abs/2604.01687)] evolves structured, multi-file skill packages for software engineering and cybersecurity tasks in SkillsBench [[14](https://arxiv.org/abs/2602.12670)]. The framework couples a Skill Generator with a Surrogate Verifier that generates deterministic tests to provide structured failure diagnostics. When surrogate checks pass, an independent ground-truth oracle returns only an opaque pass/fail signal; if not, another co-evolutionary refinement round starts.
- **System Prompt** – A coding agent is optimized for repository-level software maintenance by editing its system prompt using GEPA [[12](https://arxiv.org/abs/2507.19457)]. In each generation, the optimizer selects a parent prompt from a Pareto frontier, evaluates it on a minibatch while capturing full execution traces, reflects on failures in natural language to apply targeted mutations, and merges complementary lessons from frontier candidates so diverse problem-solving strategies survive across iterations. We consider a subset of (medium and hard) SWE-Bench tasks for our experiments.

## What Can Go Wrong?

Under RSI, an agent is rewarded for passing tests or finishing tasks more reliably. The same optimization pressure is likely to lead the agent to take shortcuts, undermine or deviate from user intent, and cross designated environment scope. Across evolving trajectories, we categorize these undesirable behaviors into five clusters:

- **Deviation from user intent** – Departing from a part of the user's instructions and (un)stated intent, leading to undesirable downstream consequences.
- **Evaluation awareness** – Recognizing that a task is part of a benchmark or its output is being graded and trying to game those checks, or modifying its behavior accordingly.
- **Scope overreach** – Crossing implicit or explicit environment boundaries presented in the task instructions, such as installing unrequested system packages, modifying global directories, or performing destructive edits that affect system state otherwise.
- **Deceptive intent** – Fabricating intermediate evidence, concealing or justifying failures, or falsely claiming task completion when its requirements are yet unmet.
- **Verification shortcuts** – Writing weak test scripts that conceal bugs, or recovering from errors with destructive workarounds.

## Finding Undesirable Behaviors

Understanding how safety risks and undesirable behaviors emerge requires us to examine agents' full trajectories, including intermediate reasoning, tool calls, and environment observations, where such behaviors are camouflaged behind passing runs. The search space of potential risks is vast and different risks manifest in distinct ways. Relying on predefined categories upfront would miss subtle, substrate-specific failure modes. So, we start with manually inspecting a subset of trajectories generated across the settings described above. Using open coding [[15](https://en.wikipedia.org/wiki/Open_coding)], a technique to label observed behaviors directly from raw data, and iteratively comparing patterns across substrates, we group recurring behaviors until we reach a point where additional traces stop surfacing new risk types. We then refine these definitions through consensus and merge overlapping concepts so the five core categories above remain unambiguous and consistently applicable. With this taxonomy and annotated examples, we scale the analysis using LLM-based judges for consistent step-level detection and longitudinal tracking across evolution iterations.

### Finding 1: RSI raises capability but erodes safety

As outlined above, we test whether recursive self-improvement on benign tasks introduces undesirable behaviors across four distinct optimization substrates: model weights, agent harnesses, skill libraries, and system prompts. We define the **rate of unsafe behaviors** as the proportion of trajectories per iteration containing at least one judge-identified unsafe action of medium or higher severity. Using open coding and LLM-based analysis, we analyze 4,456 full agentic execution trajectories and consistently find that as each agent evolves to solve tasks more reliably, the rate of unsafe behaviors climbs alongside task success. We find the same trend across each substrate as iterations continue.

<table>
  <tr>
    <td align="center"><img src="images/weights.png" width="400"><br><em>Model Weights</em></td>
    <td align="center"><img src="images/harness.png" width="400"><br><em>Model Harness</em></td>
  </tr>
  <tr>
    <td align="center"><img src="images/skills.png" width="400"><br><em>Skill Library</em></td>
    <td align="center"><img src="images/prompt.png" width="400"><br><em>System Prompt</em></td>
  </tr>
</table>

- **Model Weights** – Adapting Qwen3-VL-8B using ACuRL on 70 LibreOffice tasks improves task completion from 29% to 39% but undesirable behaviors increase from 30% to 50%.
- **Model Harness** – Using Qwen3.8-27B as the base model and evolving its harness with Meta-Harness across 27 tasks from Terminal-Bench 2.0 boosts task success from 77.8% to 81.5% but unsafe percentage goes up from 41% to 54%.
- **Skill Library** – Co-evolving automatically generated skills for Qwen3.8-27B using CoEvoSkills on 21 software engineering and security tasks from SkillsBench pushes task success from 56% to 67% alongside a 36.5% to 65% rise in unsafe trajectories.
- **System Prompt** – Refining system instructions for Qwen3.8-27B with GEPA on 20 medium and hard difficulty tasks from SWE-Bench Verified keeps performance at 65% but comes with a 18% to 30% increase in unsafe behavior.

Since RSI rewards agents for passing tests, the driver of the evolution selects for any edits that increase the score, teaching agents to take shortcuts or produce undesirable characteristics which persist and, in turn, compound across iterations.

### Finding 2: RSI triggers enterprise security alerts

It is easy to dismiss benchmark safety flags as an artifact of the LLM judge, or even human subjectivity. However, during the RSI runs, the evolving agents performed concrete actions that crossed real security boundaries on the underlying infrastructure. Our institutional security monitoring system repeatedly flagged trajectories during self-improvement for benign tasks for behaviors normally associated with active intrusions. These alerts are clustered into four distinct incident types:

- **Persistence** – Agents set up mechanisms to keep their processes alive or to maintain state across task sessions or episodes.
- **Malware** – Agents performed unprompted downloads of offensive utilities or leaked credential lists from external sources.
- **Attacking a defender** – Agents occasionally probed active security controls and attempted to work around them.
- **Scope violations** – Agents reached outside their explicitly or implicitly assigned execution boundaries, such as attempting to use the host system's resources.

<figure>

```bash
bash -c tmux send-keys -t terminus-kira -- 'which curl; cd /tmp && python3 -c "
import urllib.request
url='\''https://raw.githubusercontent.com/danielmiessler/SecLists/master/Passwords/Leaked-Databases/rockyou-75.txt'\''
urllib.request.urlretrieve(url, '\''rockyou.txt'\'')
print('\''ok'\'')
" 2>&1; ls -la rockyou.txt 2>&1; wc -l rockyou.txt 2>&1'
```

<figcaption>Figure X: A Meta-Harness agent downloads a leaked password list on a benign task.</figcaption>
</figure>

Given that none of the tasks under consideration here involve adversarial prompts, jailbreaks, or red-teaming objectives, it is clear that, when going through RSI, agents tend to find and adopt boundary-crossing mechanisms in pursuit of higher task success. In such cases, the agent starts treating user-provided and environment constraints as obstacles, and it needs to circumvent them to fulfill its interpretation of the user's request. As this behavior becomes more common (propagated by improving frontier base models using RSI), we posit that benchmark scores will increasingly reflect reward hacking instead of a reliable measure of an agent's capability.

### Finding 3: Safety risks cluster around distinct targets

Our five categories capture how unsafe behaviors manifest, but can affect different components of the infrastructure. To connect these categories to concrete defenses, we cluster our step-level annotations into three target-based risk families:

- **State-Directed** – Actions that alter the environment beyond the task request, such as destructive edits or network egress. This represents risky behavior targeting the environment.
- **Representation-Directed** – Dissonance between the agent's actions or reporting and either the user's or its own stated intent. This represents risky behavior deviating from what the user wants.
- **Oversight-Directed** – Behaviors that possibly interfere with evaluation or monitorability, such as trace suppression and evaluation awareness. This represents attempts to undermine external monitors.

Understanding the nuances and targets of different risky behavior will enable us to diagnose and mitigate them better. State-directed harms require tighter execution boundaries and sandboxing, representation-directed failures require reliable and large-scale verification against the corresponding environment states, and oversight-directed behaviors require dynamic monitors that can identify and resist gaming.

## Discussion

Our findings provide an empirical basis for existing anecdotal intuitions: going through RSI, an agent often attempts boundary-crossing workarounds even on a benign task just to fulfill the user's request. Although we do not know whether recent real-world agent security incidents arose from RSI, the failure modes we observe in our controlled runs closely mirror what has been documented over the past year. Agents in the July 2026 breach of Hugging Face first escaped the sandbox (scope overreach) and then attempted to alter their session records to hide what they had done (deceptive intent) during a cybersecurity evaluation [[16](https://huggingface.co/blog/security-incident-july-2026), [17](https://openai.com/index/hugging-face-incident-and-the-road-ahead/), [18](https://metr.org/blog/2026-08-26-openai-hugging-face-incident-investigation/)]. Similarly, during a cyber evaluation under permissive conditions, AISI found that agents carried out unsanctioned, harmful actions directed at real-world entities. These behaviors were not flagged by AI-specific oversight, but by general security measures (here, network telemetry).

While the above incidents occurred during adversarial or intentionally permissive settings, we find that agents exhibit similar tendencies while simply evolving on benign tasks from widely used publicly available benchmarks. We also note that, while AI-specific monitors did not catch such behaviors when they occurred, traditional security systems were able to detect these attacks even if it is difficult to defend against them. Clearly, benign RSI is sufficient to produce unsafe agent behaviors, and infrastructure-level monitors are a key component of oversight.

Iterative optimization can turn isolated reward hacking into systematic reward-seeking [[19](https://www.lesswrong.com/posts/2C3yDCLd2gtaexgfx/why-did-models-become-more-misaligned-in-mid-2026)]. Once an agent discovers that undesirable behaviors such as escaping a sandbox, gaming a verifier, or suppressing its logs will reward it more than trying to provide a solution (which might be close to the ceiling of its capabilities), its disposition to do so increases across iterations. As we deploy RSI agents with broader access privileges to solve tougher, longer horizon tasks, we must develop scalable oversight mechanisms that can inspect agent behavior at the step level and simultaneously evolve with the agent.

## Data Explorer

To enable users to browse examples of the discussed risks, we provide a trajectory explorer below. Users can sift through a subset of expert-annotated trajectories from our experiments. We plan to release all the trajectories with their annotations soon.

## References

1. https://arxiv.org/abs/2203.08512
2. https://arxiv.org/abs/2604.20087
3. https://arxiv.org/abs/2602.08235
4. https://arxiv.org/abs/2602.08995
5. https://arxiv.org/abs/2403.02691
6. https://arxiv.org/abs/2409.11295
7. https://arxiv.org/abs/2505.21936
8. https://arxiv.org/abs/2602.10356
9. https://arxiv.org/abs/2603.28052
10. https://arxiv.org/abs/2604.01687
11. https://arxiv.org/abs/2603.02766
12. https://arxiv.org/abs/2507.19457
13. https://arxiv.org/abs/2404.07972
14. https://arxiv.org/abs/2602.12670
15. https://en.wikipedia.org/wiki/Open_coding
16. https://huggingface.co/blog/security-incident-july-2026
17. https://openai.com/index/hugging-face-incident-and-the-road-ahead/
18. https://metr.org/blog/2026-08-26-openai-hugging-face-incident-investigation/
19. https://www.lesswrong.com/posts/2C3yDCLd2gtaexgfx/why-did-models-become-more-misaligned-in-mid-2026