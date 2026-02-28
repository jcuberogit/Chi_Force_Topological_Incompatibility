# χ-Force Postulate — Topological Microtubule Lattice v2

Quantum experiment testing whether a **helical entanglement topology** (modeled after microtubule geometry) provides inherent dephasing protection compared to a linear Bell-state chain.

## Lattice Structure

```
Ring 0:   q0 ─ q1 ─ q2 ─ ... ─ q12 ─╮
          │ ╲   │ ╲   │ ╲        │ ╲  │  (Z₁₃ cyclic + 3-start helix)
Ring 1:   q13─ q14─ q15─ ... ─ q25 ─╯
```

- **13 protofilaments** per ring (biological tubulin constant)
- **3-start helix** offset between rings (α/β tubulin seam)
- **26 total qubits** (2 rings × 13), well within ibm_fez's 156

## v2 Upgrades

### 1. Vacuum Control (Empty Circuit)
Measures **intrinsic machine noise** (readout assignment error + thermal excitation) with zero entanglement gates, using identity-gate delays matching the RZZ layer wall-clock time. The noise floor `(1 - F_vacuum)` is subtracted from both topological and linear fidelities for a fair `ΔF_corrected`.

### 2. TREX Error Mitigation
Enables **Twirled Readout Error eXtinction** (`resilience_level=1`) on IBM Runtime. Randomly flips classical bits before measurement and corrects in post-processing — reduces assignment errors without expensive calibration circuits (lighter than full M3).

### 3. RZZ(θ) Phyllotaxis Phase + Golden Angle Resonance Sweep
Replaces static CZ gates with **RZZ(θ)** rotations. At `θ = π/2` this reproduces CZ. The `--resonance-sweep` mode tests 5 angles (π/4, π/3, π/2, **Golden Angle 137.5°**, π) to find the **χ-peak** — if fidelity peaks at the Golden Angle, that's the mathematical signature of Sacred Geometry in quantum hardware.

## Setup

```bash
cd /Users/jcubero/ParadigmStore/Lucid-Interactivo-10x/quantum
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Usage

### Local Noisy Simulator (test first)
```bash
# Default CZ angle (π/2)
python chi_force_topological_lattice.py

# Golden Angle
python chi_force_topological_lattice.py --angle 2.3998

# Full resonance sweep (5 angles)
python chi_force_topological_lattice.py --resonance-sweep
```

### IBM Q Hardware (ibm_fez)
```bash
# First run — saves your token, with TREX mitigation
python chi_force_topological_lattice.py --hardware --mitigation --token "YOUR_TOKEN" --save-token

# Full sweep on hardware with mitigation
python chi_force_topological_lattice.py --hardware --mitigation --resonance-sweep
```

### Options
| Flag | Description |
|------|-------------|
| `--hardware` | Run on ibm_fez instead of local simulator |
| `--token` | IBM Quantum API token |
| `--save-token` | Persist token to disk |
| `--shots N` | Shots per circuit (default: 8192) |
| `--mitigation` | Enable TREX readout error mitigation (resilience_level=1) |
| `--angle THETA` | Set the RZZ rotation angle in radians (default: π/2 for CZ equivalent) |
| `--resonance-sweep` | Run 5 circuits with different angles to find the χ-peak |

## What It Measures

| Circuit | Structure | Purpose |
|---------|-----------|---------|
| **Topological** | H → RZZ(θ) on helical edges → H → Measure | Sacred Geometry entanglement |
| **Linear** | H → CX(pairs) → Measure | No-topology baseline |
| **Vacuum** | Id(delay) → Measure | Intrinsic machine noise floor |

### Fidelity Pipeline
1. **Hellinger Fidelity** F_H(ideal, hardware) for all 3 circuits
2. **Noise floor** = `1 - F_vacuum` (readout error baseline)
3. **Corrected fidelity** = `F_raw - noise_floor`
4. **ΔF** = `F_topo_corrected - F_linear_corrected` (positive = topology wins)

## Output

Results exported as JSON: `chi_force_results_YYYYMMDD_HHMMSS.json`

### Resonance Sweep Output
When using `--resonance-sweep`, the JSON contains results for all 5 angles plus identification of the peak. If the peak occurs at θ = 137.5° (Golden Angle), the script reports:

```
✦✦✦ GOLDEN ANGLE IS THE χ-PEAK ✦✦✦
Sacred Geometry signature DETECTED in quantum hardware!
```
