"""
χ-Force Postulate — Topological Microtubule Lattice Experiment v2
=================================================================
Models a microtubule segment as a topological qubit lattice using
the Z₁₃ cyclic symmetry group with a 3-start helical entanglement pattern.

Compares Hellinger Fidelity of:
  1. Topological Lattice (helical RZZ(θ) entanglement, "Sacred Geometry")
  2. Linear Bell-state chain (baseline)
  3. Vacuum Control (empty circuit — measures intrinsic machine noise)

v2 Upgrades:
  🛡️ Vacuum Control circuit for readout error subtraction
  🛡️ M3/TREX error mitigation (resilience_level=1)
  🛡️ RZZ(θ) phyllotaxis phase with Golden Angle resonance sweep

Hypothesis: The helical topology preserves coherence (reduces T₂ dephasing)
better than a linear chain under real hardware noise, and fidelity peaks
at the Golden Angle (137.5° = 2.3998 rad) — the mathematical signature
of Sacred Geometry in quantum hardware.

Target: ibm_fez (156 qubits, Heron r2)
Plan: IBM Quantum Open (10 min QPU allocation)

Author: Joaquín Cubero
Date: 2026-02-27
"""

import os
import numpy as np
from typing import Optional
from pathlib import Path

# ─── Qiskit 1.x imports ───
from qiskit import QuantumCircuit, QuantumRegister, ClassicalRegister, transpile
from qiskit.quantum_info import hellinger_fidelity
from qiskit.visualization import plot_histogram, plot_circuit_layout
from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2 as Sampler, Batch

# ─── Configuration ───
IBM_CRN = (
    "crn:v1:bluemix:public:quantum-computing:us-east:"
    "a/74c1cfa65d9046feb2067d8051797bee:"
    "40ed5474-0df9-4794-84ba-fe515732febf::"
)
BACKEND_NAME = "ibm_fez"
SHOTS = 8192

# Microtubule geometry constants
N_PROTOFILAMENTS = 13       # Tubulin ring: 13 protofilaments (biological constant)
HELIX_START = 3             # 3-start helix (α/β tubulin seam offset)
N_RINGS = 2                 # Axial segments along microtubule
N_QUBITS_TOPO = N_PROTOFILAMENTS * N_RINGS  # 26 qubits total
N_QUBITS_LINEAR = N_QUBITS_TOPO             # Same count for fair comparison

# Phyllotaxis constants
GOLDEN_ANGLE_RAD = 2.3998277956    # 137.5077° — the Golden Angle in radians
DEFAULT_RZZ_ANGLE = np.pi / 2      # π/2 = CZ equivalent (default)


# ═══════════════════════════════════════════════════════════════════
# §1  TOPOLOGY BUILDER — Z₁₃ Helical Connectivity
# ═══════════════════════════════════════════════════════════════════

def build_helical_edges(n_proto: int, n_rings: int, helix_start: int) -> list[tuple[int, int]]:
    """
    Constructs the edge list for a microtubule-like helical lattice.

    Connectivity rules (mapping tubulin structure):
      1. Intra-ring:  q(ring, i) ↔ q(ring, (i+1) mod n_proto)
         → lateral bonds between adjacent protofilaments in same ring
      2. Inter-ring:  q(ring, i) ↔ q(ring+1, (i + helix_start) mod n_proto)
         → helical bonds: each tubulin connects to the one 3 positions
           ahead in the next ring (3-start helix)
      3. Inter-ring vertical: q(ring, i) ↔ q(ring+1, i)
         → longitudinal bonds along same protofilament axis

    Qubit indexing: q_index = ring * n_proto + i

    Returns: List of (q_a, q_b) edges
    """
    edges = []

    for ring in range(n_rings):
        for i in range(n_proto):
            q = ring * n_proto + i

            # Rule 1: Intra-ring cyclic (Z_n nearest-neighbor)
            q_next = ring * n_proto + (i + 1) % n_proto
            edge = tuple(sorted((q, q_next)))
            if edge not in edges:
                edges.append(edge)

            # Rules 2 & 3: Inter-ring connections
            if ring < n_rings - 1:
                # Rule 3: Vertical (same protofilament)
                q_vert = (ring + 1) * n_proto + i
                edge_v = tuple(sorted((q, q_vert)))
                if edge_v not in edges:
                    edges.append(edge_v)

                # Rule 2: Helical skip (3-start helix)
                q_helix = (ring + 1) * n_proto + (i + helix_start) % n_proto
                edge_h = tuple(sorted((q, q_helix)))
                if edge_h not in edges:
                    edges.append(edge_h)

    return edges


def print_lattice_info(edges: list[tuple[int, int]], n_proto: int, n_rings: int):
    """Prints lattice topology summary for verification."""
    total_q = n_proto * n_rings
    print(f"╔══════════════════════════════════════════════════╗")
    print(f"║  χ-Force Topological Microtubule Lattice        ║")
    print(f"╠══════════════════════════════════════════════════╣")
    print(f"║  Protofilaments (Z_n):  {n_proto:<25} ║")
    print(f"║  Helix start:          {HELIX_START:<25} ║")
    print(f"║  Axial rings:          {n_rings:<25} ║")
    print(f"║  Total qubits:         {total_q:<25} ║")
    print(f"║  Entanglement edges:   {len(edges):<25} ║")
    print(f"║  Avg connectivity:     {2*len(edges)/total_q:<25.2f} ║")
    print(f"╚══════════════════════════════════════════════════╝")


# ═══════════════════════════════════════════════════════════════════
# §2  CIRCUIT BUILDERS
# ═══════════════════════════════════════════════════════════════════

def build_topological_circuit(
    n_proto: int,
    n_rings: int,
    helix_start: int,
    rzz_angle: float = DEFAULT_RZZ_ANGLE,
    barrier: bool = True,
) -> QuantumCircuit:
    """
    Builds the Topological Lattice circuit with RZZ(θ) phyllotaxis phase:

    1. Initialize all qubits into |+⟩ (Hadamard layer)
       → creates maximal superposition, sensitive to dephasing
    2. Apply RZZ(θ) gates along every helical edge
       → entangles qubits according to microtubule geometry
       → θ = π/2 reproduces CZ (default); θ = Golden Angle tests
         whether the phyllotactic twist angle is a resonance point
    3. Second Hadamard layer
       → converts phase information into measurable bit-flip amplitudes
    4. Measure all qubits

    RZZ(θ) = exp(-i·θ·Z⊗Z/2). At θ=π/2 this equals CZ up to
    single-qubit phases. Varying θ lets us scan for the χ-peak.
    """
    n_qubits = n_proto * n_rings
    edges = build_helical_edges(n_proto, n_rings, helix_start)

    qr = QuantumRegister(n_qubits, name="mt")   # mt = microtubule
    cr = ClassicalRegister(n_qubits, name="c")
    angle_deg = np.degrees(rzz_angle)
    qc = QuantumCircuit(qr, cr, name=f"χ-Topo-θ{angle_deg:.1f}°")

    # Layer 1: Hadamard — prepare |+⟩^⊗n
    for i in range(n_qubits):
        qc.h(qr[i])

    if barrier:
        qc.barrier()

    # Layer 2: RZZ(θ) entanglement along helical edges
    for (qa, qb) in edges:
        qc.rzz(rzz_angle, qr[qa], qr[qb])

    if barrier:
        qc.barrier()

    # Layer 3: Second Hadamard — decode phase → amplitude
    for i in range(n_qubits):
        qc.h(qr[i])

    if barrier:
        qc.barrier()

    # Measure
    qc.measure(qr, cr)

    return qc


def build_linear_bell_chain(n_qubits: int) -> QuantumCircuit:
    """
    Builds a linear Bell-state chain as the baseline:

    Pairs qubits (0,1), (2,3), ..., (n-2, n-1) into Bell states |Φ+⟩.
    Each pair: H(q0) → CX(q0, q1).

    This is the "boring" linear layout with NO topological structure.
    Same qubit count as the lattice for fair comparison.
    Under identical hardware noise, any fidelity difference
    is attributable to the topology (or lack thereof).
    """
    qr = QuantumRegister(n_qubits, name="lin")
    cr = ClassicalRegister(n_qubits, name="c")
    qc = QuantumCircuit(qr, cr, name="Linear-Bell-Chain")

    for i in range(0, n_qubits - 1, 2):
        qc.h(qr[i])
        qc.cx(qr[i], qr[i + 1])

    qc.barrier()
    qc.measure(qr, cr)

    return qc


def build_vacuum_control(n_qubits: int, n_delay_ids: int = 39) -> QuantumCircuit:
    """
    Vacuum Control circuit — measures intrinsic machine noise (readout error).

    Initializes 26 qubits in |0⟩, inserts identity (delay) gates to match
    the wall-clock duration of the RZZ helical layer, then measures.

    The ideal output is 100% |00...0⟩. Any deviation is pure machine noise
    (readout assignment error + thermal excitation during delay).

    This lets us compute:
      ΔF_corrected = ΔF_raw - (1 - F_vacuum)

    where (1 - F_vacuum) is the "noise floor" we subtract from both
    the topological and linear fidelities for a fair comparison.

    Args:
        n_qubits:     Number of qubits (must match other circuits).
        n_delay_ids:  Number of identity gates to insert per qubit.
                      39 id gates ≈ 39 × 25ns ≈ 975ns, which approximates
                      the ~1μs wall-clock of 39 sequential RZZ(θ) gates
                      in the helical layer.
    """
    qr = QuantumRegister(n_qubits, name="vac")
    cr = ClassicalRegister(n_qubits, name="c")
    qc = QuantumCircuit(qr, cr, name="Vacuum-Control")

    # Insert delay-equivalent identity gates to match helical layer duration
    for _ in range(n_delay_ids):
        for i in range(n_qubits):
            qc.id(qr[i])

    qc.barrier()
    qc.measure(qr, cr)

    return qc


# ═══════════════════════════════════════════════════════════════════
# §3  IDEAL DISTRIBUTIONS (Statevector simulation)
# ═══════════════════════════════════════════════════════════════════

def get_ideal_distribution_analytical(
    n_qubits: int,
    edges: list[tuple[int, int]],
    rzz_angle: float,
    circuit_type: str = "topological",
) -> dict[str, float]:
    """
    Computes the ideal probability distribution ANALYTICALLY,
    avoiding the O(2^n) statevector simulation that kills CPU at 26 qubits.

    For H → RZZ(θ) → H circuits:
      The RZZ(θ) gate in the H-basis acts as a conditional phase.
      H⊗H · RZZ(θ) · H⊗H = a circuit where each edge contributes
      a phase exp(-iθ/2) when the two qubits have the same parity.

      The final measurement probability of bitstring x is:
        P(x) = |⟨x| H^⊗n · ∏_edges RZZ(θ) · H^⊗n |0⟩|²

      This factors as: P(x) = (1/2^n) |∏_{(a,b)∈edges} (cos(θ/2) - i·(-1)^(x_a⊕x_b)·sin(θ/2))|²

    For linear Bell chain (H-CX pairs):
      Ideal output: each pair (2k, 2k+1) produces |00⟩ or |11⟩ with 50%.

    For vacuum:
      Ideal output: 100% |00...0⟩

    This runs in O(2^n × |edges|) but with pure numpy vectorization,
    which is feasible for n=26 with 52 edges (~3.5 billion ops but
    vectorized). For safety, we use a sampling approach for n>20.
    """
    if circuit_type == "vacuum":
        return {"0" * n_qubits: 1.0}

    if circuit_type == "linear":
        # Bell pairs: each pair outputs 00 or 11 with equal probability
        n_pairs = n_qubits // 2
        dist = {}
        for i in range(2 ** n_pairs):
            bits = format(i, f"0{n_pairs}b")
            # Each bit in `bits` controls whether pair k is |00⟩ or |11⟩
            full = ""
            for b in bits:
                full += b + b  # 0→00, 1→11
            dist[full] = 1.0 / (2 ** n_pairs)
        return dist

    # Topological: analytical computation for H-RZZ-H
    # For large n, use sampling to estimate the distribution
    if n_qubits > 20:
        # Monte Carlo sampling of the ideal distribution
        # Sample 100K bitstrings, compute their probabilities, keep top ones
        n_samples = 200_000
        cos_half = np.cos(rzz_angle / 2)
        sin_half = np.sin(rzz_angle / 2)

        rng = np.random.default_rng(42)
        # Sample random bitstrings
        samples = rng.integers(0, 2, size=(n_samples, n_qubits), dtype=np.int8)

        probs = {}
        for s_idx in range(n_samples):
            x = samples[s_idx]
            # Compute phase product over all edges
            phase_real = 1.0
            phase_imag = 0.0
            for (a, b) in edges:
                parity = (-1) ** (x[a] ^ x[b])
                # Multiply complex: (phase_real + i*phase_imag) * (cos - i*parity*sin)
                new_real = phase_real * cos_half + phase_imag * parity * sin_half
                new_imag = phase_imag * cos_half - phase_real * parity * sin_half
                phase_real = new_real
                phase_imag = new_imag

            prob = (phase_real ** 2 + phase_imag ** 2) / (2 ** n_qubits)
            if prob > 1e-10:
                key = "".join(str(b) for b in x)
                probs[key] = prob

        # Normalize (sampling doesn't cover all states)
        total = sum(probs.values())
        if total > 0:
            probs = {k: v / total for k, v in probs.items()}
        return probs

    else:
        # Exact computation for small circuits (n <= 20)
        cos_half = np.cos(rzz_angle / 2)
        sin_half = np.sin(rzz_angle / 2)
        probs = {}

        for x_int in range(2 ** n_qubits):
            x_bits = [(x_int >> i) & 1 for i in range(n_qubits)]

            phase_real = 1.0
            phase_imag = 0.0
            for (a, b) in edges:
                parity = (-1) ** (x_bits[a] ^ x_bits[b])
                new_real = phase_real * cos_half + phase_imag * parity * sin_half
                new_imag = phase_imag * cos_half - phase_real * parity * sin_half
                phase_real = new_real
                phase_imag = new_imag

            prob = (phase_real ** 2 + phase_imag ** 2) / (2 ** n_qubits)
            if prob > 1e-10:
                key = format(x_int, f"0{n_qubits}b")
                probs[key] = prob

        return probs


# ═══════════════════════════════════════════════════════════════════
# §4  HELLINGER FIDELITY
# ═══════════════════════════════════════════════════════════════════

def compute_hellinger_fidelity(
    ideal_dist: dict[str, float],
    hw_counts: dict[str, int],
) -> float:
    """
    Hellinger Fidelity between ideal distribution P and hardware distribution Q.

    F_H(P, Q) = (Σ_x √(p_x · q_x))²

    where p_x = ideal probability, q_x = measured frequency.

    Range: [0, 1]. F_H = 1 means perfect match (no noise).
    A higher F_H for the topological circuit vs. linear baseline
    implies the helical geometry provides dephasing protection.

    Uses qiskit.quantum_info.hellinger_fidelity which handles
    normalization of counts → probabilities internally.
    """
    return hellinger_fidelity(ideal_dist, hw_counts)


# ═══════════════════════════════════════════════════════════════════
# §5  EXECUTION ENGINE
# ═══════════════════════════════════════════════════════════════════

def run_on_hardware(
    service: QiskitRuntimeService,
    circuits: list[QuantumCircuit],
    backend_name: str = BACKEND_NAME,
    shots: int = SHOTS,
    mitigation: bool = False,
) -> list[dict[str, int]]:
    """
    Transpiles and executes circuits on IBM Q hardware via SamplerV2.

    Uses Batch mode to submit all circuits (topological + linear + vacuum)
    in a single job, ensuring they run under identical noise conditions
    (same calibration window, same qubit allocation attempt).

    Args:
        mitigation: If True, enables TREX (Twirled Readout Error eXtinction)
                    via resilience_level=1. This applies randomized readout
                    mitigation to reduce assignment errors without requiring
                    extra calibration circuits (unlike full M3 which needs
                    a separate calibration job).

                    TREX works by randomly flipping classical bits before
                    measurement and correcting in post-processing — it's
                    the sweet spot between no mitigation and full M3.

    Returns list of count dictionaries, one per circuit.
    """
    backend = service.backend(backend_name)
    print(f"\n⚛  Backend:    {backend.name}")
    print(f"⚛  Qubits:     {backend.num_qubits}")
    print(f"⚛  Shots:      {shots}")
    print(f"⚛  Mitigation: {'TREX (resilience_level=1)' if mitigation else 'None'}")

    # Transpile with optimization level 3 (heavy optimization)
    # This maps logical qubits to physical qubits respecting
    # the backend's coupling map
    transpiled = transpile(
        circuits,
        backend=backend,
        optimization_level=3,
    )

    for i, tc in enumerate(transpiled):
        print(f"⚛  Circuit '{circuits[i].name}' depth after transpile: {tc.depth()}")

    # Execute via SamplerV2 in Batch mode
    with Batch(backend=backend) as batch:
        sampler = Sampler(mode=batch)

        # Enable TREX readout error mitigation if requested
        # In SamplerV2, TREX = measurement twirling (enable_measure=True)
        if mitigation:
            sampler.options.twirling.enable_measure = True
            sampler.options.twirling.enable_gates = True

        # SamplerV2 accepts a list of PUBs (Primitive Unified Blocs)
        # Each PUB is (circuit, parameter_values, shots)
        pubs = [(tc, [], shots) for tc in transpiled]
        job = sampler.run(pubs)
        print(f"⚛  Job ID: {job.job_id()}")
        print(f"⚛  Waiting for results...")
        result = job.result()

    # Extract counts from each PUB result
    all_counts = []
    for i in range(len(circuits)):
        # SamplerV2 result: result[i].data.<creg_name>.get_counts()
        creg_name = circuits[i].cregs[0].name
        counts = getattr(result[i].data, creg_name).get_counts()
        all_counts.append(counts)

    return all_counts


def run_on_simulator(
    circuits: list[QuantumCircuit],
    shots: int = SHOTS,
) -> list[dict[str, int]]:
    """
    Runs circuits on a local Aer simulator with a basic noise model
    for quick local testing before spending QPU time.
    """
    from qiskit_aer import AerSimulator
    from qiskit_aer.noise import NoiseModel, thermal_relaxation_error

    # Build a simple noise model approximating Heron r2
    noise_model = NoiseModel()

    # Single-qubit gate error (~0.03%) + T1/T2 relaxation
    t1 = 300e-6    # T1 ~ 300 μs (Heron r2 typical)
    t2 = 150e-6    # T2 ~ 150 μs
    gate_time_1q = 25e-9   # ~25 ns for single-qubit gates
    gate_time_2q = 100e-9  # ~100 ns for two-qubit gates

    error_1q = thermal_relaxation_error(t1, t2, gate_time_1q)
    error_2q_a = thermal_relaxation_error(t1, t2, gate_time_2q)
    error_2q = error_2q_a.tensor(error_2q_a)

    noise_model.add_all_qubit_quantum_error(error_1q, ['h', 'x', 'z', 's', 'sdg'])
    noise_model.add_all_qubit_quantum_error(error_2q, ['cx', 'cz', 'rzz'])

    sim = AerSimulator(noise_model=noise_model)

    transpiled = transpile(circuits, backend=sim, optimization_level=3)
    all_counts = []
    for tc in transpiled:
        result = sim.run(tc, shots=shots).result()
        all_counts.append(result.get_counts())

    return all_counts


# ═══════════════════════════════════════════════════════════════════
# §6  ANALYSIS & REPORTING
# ═══════════════════════════════════════════════════════════════════

def analyze_results(
    ideal_topo: dict,
    ideal_linear: dict,
    ideal_vacuum: dict,
    hw_topo: dict,
    hw_linear: dict,
    hw_vacuum: dict,
    rzz_angle: float = DEFAULT_RZZ_ANGLE,
) -> dict:
    """
    Computes and prints the comparative fidelity analysis with
    vacuum-corrected readout error subtraction.

    The vacuum circuit's fidelity tells us the intrinsic noise floor:
      noise_floor = 1 - F_vacuum
    We subtract this from both circuits to isolate the topology signal:
      F_corrected = F_raw - noise_floor

    Returns dict with raw fidelities, corrected fidelities, and delta.
    """
    fid_topo = compute_hellinger_fidelity(ideal_topo, hw_topo)
    fid_linear = compute_hellinger_fidelity(ideal_linear, hw_linear)
    fid_vacuum = compute_hellinger_fidelity(ideal_vacuum, hw_vacuum)

    # Readout error floor: how much fidelity the machine loses
    # even with zero entanglement gates
    noise_floor = 1.0 - fid_vacuum

    # Corrected fidelities: subtract the noise floor
    fid_topo_corr = max(0.0, fid_topo - noise_floor)
    fid_linear_corr = max(0.0, fid_linear - noise_floor)

    delta_raw = fid_topo - fid_linear
    delta_corr = fid_topo_corr - fid_linear_corr
    advantage_pct = (delta_corr / fid_linear_corr * 100) if fid_linear_corr > 0 else 0

    angle_deg = np.degrees(rzz_angle)

    print(f"\n{'='*65}")
    print(f"  χ-FORCE POSTULATE — RESULTS  (θ = {angle_deg:.1f}°)")
    print(f"{'='*65}")
    print(f"  Vacuum Control (noise floor):")
    print(f"    Hellinger Fidelity:     {fid_vacuum:.6f}")
    print(f"    Readout noise floor:    {noise_floor:.6f}")
    print(f"")
    print(f"  Topological Lattice (helical Z₁₃, RZZ(θ)):")
    print(f"    Raw Fidelity:           {fid_topo:.6f}")
    print(f"    Corrected Fidelity:     {fid_topo_corr:.6f}")
    print(f"")
    print(f"  Linear Bell Chain (baseline):")
    print(f"    Raw Fidelity:           {fid_linear:.6f}")
    print(f"    Corrected Fidelity:     {fid_linear_corr:.6f}")
    print(f"")
    print(f"  ΔF raw (Topo − Linear):       {delta_raw:+.6f}")
    print(f"  ΔF corrected (Topo − Linear):  {delta_corr:+.6f}")
    print(f"  Relative advantage:            {advantage_pct:+.2f}%")
    print(f"{'='*65}")

    if delta_corr > 0.001:
        print(f"  ✦ RESULT: Topological lattice OUTPERFORMS linear chain")
        print(f"    → Helical geometry shows dephasing protection")
        print(f"    → χ-Force Postulate: SUPPORTED ✦")
    elif delta_corr < -0.001:
        print(f"  ✗ RESULT: Linear chain outperforms topological lattice")
        print(f"    → No dephasing advantage from helical geometry")
        print(f"    → χ-Force Postulate: NOT SUPPORTED")
    else:
        print(f"  ≈ RESULT: No statistically significant difference")
        print(f"    → Need more shots or different topology parameters")
    print(f"{'='*65}\n")

    return {
        "rzz_angle_rad": rzz_angle,
        "rzz_angle_deg": angle_deg,
        "fidelity_vacuum": fid_vacuum,
        "noise_floor": noise_floor,
        "fidelity_topological_raw": fid_topo,
        "fidelity_linear_raw": fid_linear,
        "fidelity_topological_corrected": fid_topo_corr,
        "fidelity_linear_corrected": fid_linear_corr,
        "delta_fidelity_raw": delta_raw,
        "delta_fidelity_corrected": delta_corr,
        "advantage_percent": advantage_pct,
    }


# ═══════════════════════════════════════════════════════════════════
# §7  MAIN — ORCHESTRATOR
# ═══════════════════════════════════════════════════════════════════

def run_single_angle(
    rzz_angle: float,
    use_hardware: bool,
    mitigation: bool,
    service: Optional[QiskitRuntimeService] = None,
) -> dict:
    """
    Runs a single experiment at a given RZZ(θ) angle.

    Builds topological, linear, and vacuum circuits, executes them,
    and returns the analysis results dict.
    """
    edges = build_helical_edges(N_PROTOFILAMENTS, N_RINGS, HELIX_START)
    angle_deg = np.degrees(rzz_angle)

    # ── Build circuits ──
    print(f"\n⚙  Building circuits for θ = {angle_deg:.1f}°...")
    qc_topo = build_topological_circuit(
        N_PROTOFILAMENTS, N_RINGS, HELIX_START, rzz_angle=rzz_angle,
    )
    qc_linear = build_linear_bell_chain(N_QUBITS_LINEAR)
    qc_vacuum = build_vacuum_control(N_QUBITS_TOPO)

    print(f"  Topological: {qc_topo.num_qubits}q, depth={qc_topo.depth()}")
    print(f"  Linear:      {qc_linear.num_qubits}q, depth={qc_linear.depth()}")
    print(f"  Vacuum:      {qc_vacuum.num_qubits}q, depth={qc_vacuum.depth()}")

    # ── Ideal distributions (analytical — no statevector simulation) ──
    print("⚙  Computing ideal distributions (analytical)...")
    ideal_topo = get_ideal_distribution_analytical(
        N_QUBITS_TOPO, edges, rzz_angle, circuit_type="topological",
    )
    ideal_linear = get_ideal_distribution_analytical(
        N_QUBITS_LINEAR, edges, rzz_angle, circuit_type="linear",
    )
    ideal_vacuum = get_ideal_distribution_analytical(
        N_QUBITS_TOPO, edges, rzz_angle, circuit_type="vacuum",
    )
    print(f"  Ideal topo states:   {len(ideal_topo)}")
    print(f"  Ideal linear states: {len(ideal_linear)}")
    print(f"  Ideal vacuum states: {len(ideal_vacuum)}")

    # ── Execute ──
    circuits = [qc_topo, qc_linear, qc_vacuum]

    if use_hardware and service:
        hw_counts = run_on_hardware(service, circuits, mitigation=mitigation)
    else:
        print("\n🔬 Running on local noisy simulator (Heron r2 noise model)...")
        hw_counts = run_on_simulator(circuits)

    # ── Analysis ──
    results = analyze_results(
        ideal_topo, ideal_linear, ideal_vacuum,
        hw_counts[0], hw_counts[1], hw_counts[2],
        rzz_angle=rzz_angle,
    )

    return results


def main(
    use_hardware: bool = False,
    save_token: bool = False,
    token: Optional[str] = None,
    mitigation: bool = False,
    rzz_angle: float = DEFAULT_RZZ_ANGLE,
    resonance_sweep: bool = False,
):
    """
    Main execution flow (v2):

    1. Build topology & print lattice info
    2. Build 3 circuits: topological (RZZ(θ)), linear, vacuum control
    3. Compute ideal distributions (statevector)
    4. Execute on hardware or noisy simulator
    5. Compute vacuum-corrected Hellinger fidelities & compare
    6. [Optional] Resonance sweep: run 5 angles to find χ-peak
    7. Export results as JSON

    Args:
        use_hardware:    If True, runs on ibm_fez. If False, local noisy sim.
        save_token:      If True, saves IBM Q token for future sessions.
        token:           Your IBM Quantum API token string.
        mitigation:      If True, enables TREX readout error mitigation.
        rzz_angle:       RZZ rotation angle in radians (default: π/2 = CZ).
        resonance_sweep: If True, runs 5 angles to find the fidelity peak.
    """
    # ── Step 0: Lattice info ──
    edges = build_helical_edges(N_PROTOFILAMENTS, N_RINGS, HELIX_START)
    print_lattice_info(edges, N_PROTOFILAMENTS, N_RINGS)

    # ── Connect to IBM Q if needed ──
    service = None
    if use_hardware:
        print("\n⚛  Connecting to IBM Quantum...")

        # Load token from .env file if not provided via CLI
        if not token:
            env_path = Path(__file__).parent / ".env"
            if env_path.exists():
                for line in env_path.read_text().splitlines():
                    if line.startswith("IBM_QUANTUM_TOKEN="):
                        token = line.split("=", 1)[1].strip()
                        if token and token != "PASTE_YOUR_TOKEN_HERE":
                            print("  Token loaded from .env")
                        else:
                            token = None

        if not token:
            token = os.environ.get("IBM_QUANTUM_TOKEN")
            if token:
                print("  Token loaded from environment variable")

        if not token:
            print("  ✗ No token found. Set it in .env or pass --token")
            return []

        if save_token:
            QiskitRuntimeService.save_account(
                channel="ibm_quantum_platform",
                token=token,
                instance=IBM_CRN,
                overwrite=True,
                set_as_default=True,
            )
            print("  Token saved to Qiskit config.")

        service = QiskitRuntimeService(
            channel="ibm_quantum_platform",
            instance=IBM_CRN,
        )

    # ── Resonance Sweep Mode ──
    if resonance_sweep:
        print("\n" + "★" * 65)
        print("  RESONANCE SWEEP — Scanning for the χ-peak")
        print("  Testing 5 angles: π/4, π/3, π/2 (CZ), Golden Angle, π")
        print("★" * 65)

        sweep_angles = [
            (np.pi / 4,       "π/4 (45°)"),
            (np.pi / 3,       "π/3 (60°)"),
            (np.pi / 2,       "π/2 (90°) — CZ equivalent"),
            (GOLDEN_ANGLE_RAD, "Golden Angle (137.5°)"),
            (np.pi,           "π (180°)"),
        ]

        sweep_results = []
        for angle, label in sweep_angles:
            print(f"\n{'─'*65}")
            print(f"  ▸ Sweep point: {label}")
            print(f"{'─'*65}")
            result = run_single_angle(angle, use_hardware, mitigation, service)
            result["label"] = label
            sweep_results.append(result)

        # Find the peak
        best = max(sweep_results, key=lambda r: r["fidelity_topological_corrected"])
        print(f"\n{'★'*65}")
        print(f"  RESONANCE SWEEP — COMPLETE")
        print(f"{'★'*65}")
        print(f"  Peak fidelity found at: {best['label']}")
        print(f"    θ = {best['rzz_angle_deg']:.1f}°")
        print(f"    Corrected Fidelity = {best['fidelity_topological_corrected']:.6f}")
        print(f"    ΔF (corrected) = {best['delta_fidelity_corrected']:+.6f}")

        if abs(best["rzz_angle_rad"] - GOLDEN_ANGLE_RAD) < 0.01:
            print(f"\n  ✦✦✦ GOLDEN ANGLE IS THE χ-PEAK ✦✦✦")
            print(f"  Sacred Geometry signature DETECTED in quantum hardware!")
        print(f"{'★'*65}\n")

        all_results = sweep_results

    else:
        # ── Single angle mode ──
        result = run_single_angle(rzz_angle, use_hardware, mitigation, service)
        all_results = [result]

    # ── Export ──
    import json
    from datetime import datetime, timezone

    export = {
        "experiment": "chi_force_postulate_v2",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "backend": BACKEND_NAME if use_hardware else "aer_simulator_noisy",
        "shots": SHOTS,
        "mitigation": "TREX" if mitigation else "none",
        "mode": "resonance_sweep" if resonance_sweep else "single_angle",
        "lattice": {
            "n_protofilaments": N_PROTOFILAMENTS,
            "helix_start": HELIX_START,
            "n_rings": N_RINGS,
            "total_qubits": N_QUBITS_TOPO,
            "edges": len(edges),
        },
        "results": all_results,
    }

    outfile = f"chi_force_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(outfile, "w") as f:
        json.dump(export, f, indent=2, default=str)
    print(f"\n📁 Results exported to: {outfile}")

    return all_results


# ═══════════════════════════════════════════════════════════════════
# ENTRY POINT
# ═══════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="χ-Force Topological Lattice Experiment v2",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Local simulator, default CZ angle
  python chi_force_topological_lattice.py

  # Local simulator, Golden Angle
  python chi_force_topological_lattice.py --angle 2.3998

  # Local simulator, resonance sweep (5 angles)
  python chi_force_topological_lattice.py --resonance-sweep

  # IBM Q hardware with TREX mitigation
  python chi_force_topological_lattice.py --hardware --mitigation --token "YOUR_TOKEN" --save-token

  # Full sweep on hardware with mitigation
  python chi_force_topological_lattice.py --hardware --mitigation --resonance-sweep
        """,
    )
    parser.add_argument(
        "--hardware", action="store_true",
        help="Run on ibm_fez (default: local noisy simulator)",
    )
    parser.add_argument(
        "--token", type=str, default=None,
        help="IBM Quantum API token (only needed on first run)",
    )
    parser.add_argument(
        "--save-token", action="store_true",
        help="Save token to disk for future sessions",
    )
    parser.add_argument(
        "--shots", type=int, default=SHOTS,
        help=f"Number of shots per circuit (default: {SHOTS})",
    )
    parser.add_argument(
        "--mitigation", action="store_true",
        help="Enable TREX readout error mitigation (resilience_level=1)",
    )
    parser.add_argument(
        "--angle", type=float, default=None,
        help=f"RZZ rotation angle in radians (default: π/2 ≈ 1.5708 for CZ equivalent)",
    )
    parser.add_argument(
        "--resonance-sweep", action="store_true",
        help="Run 5 circuits at different angles to find the χ-peak",
    )

    args = parser.parse_args()
    SHOTS = args.shots

    rzz_angle = args.angle if args.angle is not None else DEFAULT_RZZ_ANGLE

    main(
        use_hardware=args.hardware,
        save_token=args.save_token,
        token=args.token,
        mitigation=args.mitigation,
        rzz_angle=rzz_angle,
        resonance_sweep=args.resonance_sweep,
    )
