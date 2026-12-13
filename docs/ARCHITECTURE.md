# Cyberdeck architecture

This document describes how Cyberdeck is built: its layers, the dependencies between modules, the breach state machine, the puzzle pipeline, the solver, persistence and delivery. All diagrams are written in Mermaid and render on GitHub.

## Contents

1. [System context](#1-system-context)
2. [Layered architecture](#2-layered-architecture)
3. [Module dependency graph](#3-module-dependency-graph)
4. [Screen navigation](#4-screen-navigation)
5. [Breach lifecycle](#5-breach-lifecycle)
6. [Selection rules](#6-selection-rules)
7. [Daemon state](#7-daemon-state)
8. [Puzzle generation pipeline](#8-puzzle-generation-pipeline)
9. [Solver](#9-solver)
10. [Scoring model](#10-scoring-model)
11. [Progression model](#11-progression-model)
12. [Skill tree](#12-skill-tree)
13. [Audio graph](#13-audio-graph)
14. [Persistence](#14-persistence)
15. [Build and delivery](#15-build-and-delivery)
16. [Measurements](#16-measurements)

## 1. System context

```mermaid
flowchart LR
    player([Player])
    subgraph runtime[Runtime targets]
        browser[Web browser<br/>GitHub Pages]
        electron[Electron desktop app<br/>Windows · macOS · Linux]
    end
    app[[Cyberdeck<br/>static ES-module bundle]]
    ls[(localStorage<br/>progress · perks · settings)]
    idb[(IndexedDB<br/>custom soundtrack)]
    wa{{Web Audio API<br/>real-time synthesis}}

    player -- keyboard / mouse --> browser
    player -- keyboard / mouse --> electron
    browser --> app
    electron --> app
    app <--> ls
    app <--> idb
    app --> wa
```

Cyberdeck has no server. The same Vite build is served by GitHub Pages and loaded from disk by Electron. All state lives in the player's browser profile.

## 2. Layered architecture

```mermaid
flowchart TB
    subgraph L1[Presentation · src/main.js · src/ui/styles.css]
        screens[Screens & rendering]
        input[Input: keyboard · mouse · clickable prompts]
        loop[Game loop: requestAnimationFrame]
    end
    subgraph L2[Domain engine · src/engine · pure, DOM-free]
        breach[Breach state machine]
        gen[Generator]
        solver[Solver]
        rules[Rules]
        scoring[Scoring]
        levels[Difficulty curve]
        perks[Progression & skill tree]
        rng[Seeded PRNG]
    end
    subgraph L3[Platform services]
        storage[storage.js · localStorage]
        music[musicStore.js · IndexedDB]
        audio[ui/audio.js · music.js · sfx.js · Web Audio]
    end
    L1 --> L2
    L1 --> L3
```

The engine layer imports nothing from the browser. That is what lets the whole rule set run under `node --test` and the benchmark script.

## 3. Module dependency graph

```mermaid
graph LR
    main[main.js] --> generator
    main --> breach
    main --> levels
    main --> rng
    main --> perks
    main --> storage[storage.js]
    main --> audio[ui/audio.js]
    main --> musicStore[musicStore.js]
    audio --> music[ui/music.js]
    audio --> sfx[ui/sfx.js]
    generator --> rng
    generator --> rules
    generator --> levels
    generator --> solver
    breach --> rules
    breach --> solver
    breach --> scoring
    breach --> perks
    solver --> rules
    scoring --> perks

    classDef engine fill:#3a0d12,stroke:#E0182C,color:#fff
    class generator,breach,levels,rng,perks,rules,solver,scoring engine
```

The graph is acyclic. `rules.js` is the leaf every engine module builds on.

## 4. Screen navigation

```mermaid
stateDiagram-v2
    [*] --> MainMenu
    MainMenu --> Breach: Continue
    MainMenu --> LevelSelect: Select level
    MainMenu --> SkillTree: Skill tree / perk points
    MainMenu --> Settings
    MainMenu --> Credits
    MainMenu --> [*]: Quit (desktop)
    LevelSelect --> Breach: Enter on an unlocked level
    LevelSelect --> MainMenu: Esc
    Breach --> Result: buffer full · timeout · all daemons resolved · Esc
    Result --> Breach: Retry (same seed) / New puzzle / Next level
    Result --> MainMenu: Exit interface
    SkillTree --> MainMenu: Esc
    Settings --> MainMenu: Back
    Credits --> MainMenu: Back
```

## 5. Breach lifecycle

```mermaid
stateDiagram-v2
    direction LR
    [*] --> Waiting: timerMode = firstPick
    [*] --> Running: timerMode = immediate
    Waiting --> Running: first pick
    Running --> Frozen: Freeze assist
    Frozen --> Running: freeze expires
    Running --> Running: pick / hint / undo
    Running --> Finished: buffer full
    Running --> Finished: time = 0
    Running --> Finished: every daemon uploaded or failed
    Running --> Finished: no selectable cell
    Running --> Finished: Esc (aborted)
    Finished --> [*]: scoreBreach()
```

`Breach.tick(dt)` advances the clock by `dt × timeScale`, where the Time Dilation perk sets `timeScale = 0.8`.

## 6. Selection rules

```mermaid
sequenceDiagram
    autonumber
    participant P as Player
    participant B as Breach
    participant R as rules.js
    P->>B: pick(r, c)
    B->>R: availableCells(size, picks)
    R-->>B: cells on active line, unused
    alt cell is available
        B->>B: append pick and start the timer
        B->>R: daemonStatuses(buffer, bufferSize, daemons)
        R-->>B: uploaded / pending / failed per daemon
        B->>R: isBreachOver(size, picks, bufferSize, statuses)
        R-->>B: true / false
        opt breach over
            B->>B: finish(reason) → result
        end
    else not available
        B-->>P: false (ignored)
    end
```

The active line alternates with the number of picks $k$:

$$
\text{axis}(k) = \begin{cases} \text{row } 0 & k = 0 \\ \text{column of pick } k & k \text{ odd} \\ \text{row of pick } k & k \text{ even},\ k > 0 \end{cases}
$$

## 7. Daemon state

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> Pending: matched prefix grows or resets
    Pending --> Uploaded: sequence appears contiguously in buffer
    Pending --> Failed: |seq| − matched > free slots
    Uploaded --> [*]
    Failed --> [*]
```

For a daemon of length $\ell$ whose longest matched prefix at the end of the buffer is $m$, with $f$ free slots left, the daemon fails as soon as $\ell - m > f$.

## 8. Puzzle generation pipeline

```mermaid
flowchart TD
    A([level, seed]) --> B[levelConfig: N, alphabet, buffer, planted length, daemon lengths]
    B --> C[mulberry32 PRNG from seed]
    C --> D[Draw solution string S of length planted]
    D --> E[Cut daemons out of S<br/>cover all of S · distinct · none contained in another]
    E -->|cut invalid| D
    E --> F[Embed S on a random legal path<br/>top row → column → row …]
    F --> G[Fill remaining cells from the alphabet]
    G --> H[solve puzzle]
    H --> I{every daemon installable<br/>and optimal ≥ planted − 1?}
    I -->|no · attempt < 200| D
    I -->|yes| J([puzzle + optimal path])
```

Because the PRNG is seeded, `(level, seed)` identifies a puzzle exactly. Retry replays the same seed, and the seed is shown in the matrix header.

## 9. Solver

```mermaid
flowchart TD
    S([state: picks, buffer]) --> T[target = value of uploaded + pending daemons]
    T --> L{"limit = picks + 1 … bufferSize"}
    L --> D[DFS over availableCells]
    D --> P{"installed + still-fittable value &lt; target?"}
    P -->|yes| X[prune branch]
    P -->|no| V{value = target?}
    V -->|yes| R(["return path · fewest picks"])
    V -->|no| D
    L -->|limit exhausted| B(["return best partial: max value, fewest picks"])
```

Iterative deepening guarantees the first full solution found is the shortest. The same routine powers the in-game hint, which runs from the player's current picks.

## 10. Scoring model

$$
\text{subtotal} = \sum_{d \in U} v_d\,(1 + \mu) \;+\; \mathbf{1}_{|U|>0}\left(5\,t_{\text{left}}\,\tau + 50\,s_{\text{free}}\right) \;+\; \mathbf{1}_{U = D}\,B_{\text{all}} \;+\; \mathbf{1}_{U = D \,\wedge\, |P| \le |P^*|}\,B_{\text{opt}}
$$

$$
\text{score} = \operatorname{round}\!\left(\text{subtotal} \cdot \max\!\left(0,\; 1 - a \cdot p\right)\right)
$$

| Symbol | Meaning | Default | With perks |
|---|---|---|---|
| $U$, $D$ | uploaded daemons, all daemons | | |
| $v_d$ | daemon value | 100 / 200 / 300 / 300, +50 per code beyond 3 | |
| $\mu$ | daemon multiplier | 0 | 0.1 / 0.2 / 0.3 (Datamine Mastery) |
| $\tau$ | time-bonus multiplier | 1 | 1.5 (Overclocked Uplink) |
| $s_{\text{free}}$ | unused buffer slots | | |
| $B_{\text{all}}$ | all-daemons bonus | 250 | 500 (Daemon Overload) |
| $B_{\text{opt}}$ | optimal-path bonus | 150 | 300 (Clean Execution) |
| $\lvert P\rvert$, $\lvert P^*\rvert$ | player picks, solver optimum | | |
| $a$, $p$ | assists used, penalty per assist | $p = 0.10$ | $p = 0.05$ (Light Touch) |

## 11. Progression model

Total experience is the sum of best scores, one per level $\ell$:

$$
XP = \sum_{\ell=1}^{20} \max_{\text{runs on } \ell} \text{score}
$$

The cumulative XP needed for Netrunner level $n$ is quadratic:

$$
XP(n) = 600\,(n-1) + 10\,(n-1)^2
$$

Solving for the level reached with a given XP $x$:

$$
n(x) = 1 + \left\lfloor \frac{-600 + \sqrt{600^2 + 40\,x}}{20} \right\rfloor, \qquad \text{perk points} = n(x) - 1
$$

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="figures/xp-curve-dark.svg">
  <img src="figures/xp-curve-light.svg" alt="XP curve" width="720">
</picture>

## 12. Skill tree

```mermaid
flowchart TB
    subgraph Breach
        direction LR
        EU["Extended Uplink<br/>2 · 3 · 4"] --> OU["Overclocked Uplink<br/>3 · LV 6 · EU 2"] --> BE["Buffer Expansion<br/>4 · 6 · LV 12"] --> TD["⬢ Time Dilation<br/>7 · LV 24 · 36★"]
        EU -. tier 3 .-> TD
    end
    subgraph Daemons
        direction LR
        DM["Datamine Mastery<br/>2 · 3 · 4"] --> SS["Sequence Scanner<br/>3 · LV 5"] --> CE["Clean Execution<br/>3 · LV 10"] --> DO["⬢ Daemon Overload<br/>7 · LV 22 · 36★"]
        DM -. tier 3 .-> DO
    end
    subgraph Assists
        direction LR
        HC["Hint Cache<br/>1 · 2"] --> RB["Rollback Buffer<br/>2 · 3 · LV 3"] --> CL["Cryo Loop<br/>2 · 3 · LV 8"] --> LT["⬢ Light Touch<br/>5 · LV 18 · 24★"]
        HC -. tier 2 .-> LT
    end
    classDef cap fill:#3a0d12,stroke:#E0182C,color:#fff
    class TD,DO,LT cap
```

Whole tree: 69 points. Full mastery earns about 41, so a build covers roughly 60% of the tree.

## 13. Audio graph

```mermaid
flowchart LR
    subgraph Music[Black ICE sequencer · 148 BPM · look-ahead scheduler]
        kick[Kick] --> duck[Sidechain duck]
        reese[Reese bass] --> lpf1[LFO low-pass] --> ws[Waveshaper]
        snare[Clap snare]
        perc[Industrial percussion]
        braam[Braam hits]
        chug[Power-chord chugs] --> cab[Cabinet EQ]
    end
    custom[Player's track<br/>IndexedDB] --> sel{Soundtrack}
    duck & ws & snare & perc & braam & cab --> mix[Music bus] --> sel
    sel --> menuLP[Menu low-pass<br/>opens during breach] --> mv[Music volume]
    subgraph SFX[Sound effects]
        clicks[Noise transients] & sub[Sub-bass] & metal[Inharmonic band-pass] --> rev[Convolution reverb]
    end
    rev --> sv[Effects volume]
    mv --> master[Master · mute] --> out((Speakers))
    sv --> master
```

## 14. Persistence

```mermaid
erDiagram
    SAVE ||--o{ BEST : "best[level]"
    SAVE ||--o{ PERK : "perks[id]"
    SAVE ||--|| SETTINGS : settings
    SAVE {
        int unlocked "highest unlocked level"
    }
    BEST {
        int level
        int score
        int stars "0-3"
    }
    PERK {
        string id
        int tier
    }
    SETTINGS {
        int music "0-10"
        int sfx "0-10"
        string timerMode "immediate | firstPick"
        string musicSource "original | custom"
    }
    CUSTOM_TRACK {
        blob blob "IndexedDB only"
        string name
        string type
    }
```

The save lives in `localStorage` under `cyberdeck.save.v1`. On load, `perksAreValid()` checks the perk set against the current rules. An invalid set is refunded; levels, stars and scores are kept.

## 15. Build and delivery

```mermaid
flowchart LR
    dev[git push main] --> gha[GitHub Actions<br/>deploy-pages.yml]
    subgraph build[build job · ubuntu-latest · Node 22]
        ci[npm ci<br/>ELECTRON_SKIP_BINARY_DOWNLOAD] --> test[npm test]
        test -->|fail| stop([deployment blocked])
        test -->|pass| vite[vite build → dist/]
        vite --> art[upload-pages-artifact]
    end
    gha --> ci
    art --> deploy[deploy job<br/>deploy-pages] --> pages[(bfailach.github.io/Cyberdeck)]
    local[npm run app] --> ensure[ensure-electron.cjs] --> vite2[vite build] --> el[electron .]
```

## 16. Measurements

Generation includes solver verification and any rejected attempts. Reproduce with:

```bash
node scripts/benchmark.mjs 300 > docs/figures/benchmark.json
python3 scripts/figures.py
```

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="figures/generation-time-dark.svg">
  <img src="figures/generation-time-light.svg" alt="Generation time per level" width="720">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="figures/difficulty-curve-dark.svg">
  <img src="figures/difficulty-curve-light.svg" alt="Difficulty curve" width="860">
</picture>
