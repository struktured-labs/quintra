"""The full-song, bar-by-bar fidelity gate (#1528).

Inputs, both in seconds on one clock: the take's reference (its lead onsets
with pitch, its drum onsets with class, its duration) and what the console
played (lead onsets with pitch, drum onsets with piece class, its song
length). Console time 0 is the take's first downbeat, fixed: bar k of the
console is scored against bar k of the take, and nothing searches for a
better offset.

Lead: a take onset counts when the console starts the same pitch within
one row of it (octave-folded only when `fold_ok` says hardware forced it).
Drums: onsets match one-to-one within 50 ms; class agreement is scored over
the matched pairs.
"""
from __future__ import annotations

import math

import csv
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .grid import Grid

LEAD_AGG, LEAD_BAR, LEAD_PAIR, LEAD_APEX = 0.90, 0.75, 0.90, 0.90
DRUM_F1, DRUM_BAR, DRUM_PAIR, DRUM_CLASS = 0.85, 0.70, 0.85, 0.80
LENGTH_MIN = 0.98
LOUD_R = 0.90           # per-bar Pearson r, cart gain as played vs take RMS
LOUD_R_GATED = False    # #1557 (grokbot call): reported only; heard_r is the gated rule
HEARD_R = 0.80          # #1557: per-bar r, the render's RMS vs the take's (both DC-blocked)
DC_HZ = 20.0            # high-pass before any level: the console's output capacitor
SECTION_COS = 0.50      # rule (c): console chroma change vs take's, at each take section start
SECTION_HALF = 2        # bars each side of a section start
DRUM_TOL = 0.050
LEAD_TOL_MIN = 0.050    # a lead onset's window is max(1 row, 50 ms), as CHORD_WINDOW and drums (#1565, grokbot)


def lead_tol(grid: Grid) -> float:
    """One row, but never under 50 ms: above 150 BPM a 32nd row is shorter
    than the grid's rounding plus a frame of console timing."""
    return max(grid.row_sec, LEAD_TOL_MIN)
APEX_BARS = 8
# Kit pieces -> the class a take onset is scored against.
PIECE_CLASS = {
    "kick_punch": "kick", "kick_deep": "kick", "kick_tight": "kick", "kick_boom": "kick",
    "snare_crisp": "snare", "snare_fat": "snare", "snare_clap": "snare", "snare_dark": "snare",
    "snare_ghost": "snare", "hat": "hat", "hat_ghost": "hat", "hat_open": "hat",
    "crash": "crash", "tom_hi": "tom", "tom_mid": "tom", "tom_lo": "tom",
}
TAKE_CLASS = {"kick": "kick", "snare": "snare", "clap": "snare", "closed_hat": "hat",
              "open_hat": "hat", "ride": "hat", "crash": "crash",
              "tom_hi": "tom", "tom_mid": "tom", "tom_lo": "tom"}


@dataclass
class BarRow:
    bar: int
    lead_ref: int
    lead_hit: int
    drum_ref: int
    drum_out: int
    drum_tp: int
    energy: float
    bass_ref: int = 0
    bass_hit: int = 0

    @property
    def bass(self) -> float:
        return self.bass_hit / self.bass_ref if self.bass_ref else 1.0

    @property
    def lead(self) -> float:
        return self.lead_hit / self.lead_ref if self.lead_ref else 1.0

    @property
    def drum_f1(self) -> float:
        if self.drum_ref == 0 and self.drum_out == 0:
            return 1.0
        denom = self.drum_ref + self.drum_out
        return 2 * self.drum_tp / denom if denom else 1.0


@dataclass
class Verdict:
    name: str
    bars: list[BarRow]
    lead_agg: float
    drum_f1: float
    drum_class: float
    length_ratio: float
    bar_count: tuple[int, int]
    apex: tuple[int, int, float]
    sections: list[tuple[int, float]]           # (take section start, cos)
    loudness_r: float
    failures: list[str] = field(default_factory=list)
    gains: list[int] = field(default_factory=list)
    bass_agg: float = 1.0                       # reported, not gated
    heard: list[float] = field(default_factory=list)
    heard_r: float = 0.0                        # gated at HEARD_R (#1557)
    lead_skyline: float | None = None           # #1528's onset-skyline lead, reported (#1565)

    @property
    def passed(self) -> bool:
        return not self.failures


def _pitch_ok(ref: int, out: int, fold_ok) -> bool:
    if ref == out:
        return True
    return (ref - out) % 12 == 0 and fold_ok(ref)


def match_lead(ref: list[tuple[float, int]], out: list[tuple[float, int]],
               tol: float, fold_ok=lambda m: False) -> list[bool]:
    """Per take onset: did the console start that pitch within tol of it?
    Each console onset can satisfy one take onset."""
    out_t = np.array([t for t, _ in out]) if out else np.zeros(0)
    used = np.zeros(len(out), bool)
    hit = []
    for t, m in ref:
        lo, hi = np.searchsorted(out_t, t - tol), np.searchsorted(out_t, t + tol, "right")
        best = None
        for i in range(lo, hi):
            if not used[i] and _pitch_ok(m, out[i][1], fold_ok):
                d = abs(out_t[i] - t)
                if best is None or d < best[0]:
                    best = (d, i)
        if best:
            used[best[1]] = True
        hit.append(best is not None)
    return hit


def match_drums(ref: list[tuple[float, str]], out: list[tuple[float, str]],
                tol: float = DRUM_TOL) -> list[tuple[int, int]]:
    """Greedy one-to-one pairs (ref index, out index), nearest first."""
    cand = []
    out_t = np.array([t for t, _ in out]) if out else np.zeros(0)
    for i, (t, _) in enumerate(ref):
        lo, hi = np.searchsorted(out_t, t - tol), np.searchsorted(out_t, t + tol, "right")
        cand += [(abs(out_t[j] - t), i, j) for j in range(lo, hi)]
    cand.sort()
    ur, uo, pairs = set(), set(), []
    for _, i, j in cand:
        if i not in ur and j not in uo:
            ur.add(i); uo.add(j); pairs.append((i, j))
    return pairs


def dc_block(y: np.ndarray, sr: int) -> np.ndarray:
    """y less its centred 1/DC_HZ-second moving mean: a high-pass that
    removes DC exactly and passes the music (the moving mean of a tone
    above 2 * DC_HZ is under a quarter of its amplitude). The Game Boy's
    channels are unipolar (a pulse sits at 0..vol, the wave around its
    midpoint), and the console's output capacitor removes that offset
    before anyone hears it; PyBoy's raw samples keep it, so an unfiltered
    RMS counts silence-level DC as loudness (#1557). numpy only, so the
    suite tests it without scipy."""
    y = np.asarray(y, dtype=np.float64)
    w = max(1, int(round(sr / DC_HZ)))
    if len(y) < 2:
        return y - y.mean() if len(y) else y
    c = np.concatenate([[0.0], np.cumsum(y)])
    i = np.arange(len(y))
    lo = np.clip(i - w // 2, 0, len(y))
    hi = np.clip(i - w // 2 + w, 0, len(y))
    return y - (c[hi] - c[lo]) / (hi - lo)


def bar_features(audio: Path, bar_starts: list[float]) -> tuple[np.ndarray, np.ndarray]:
    """Per bar: RMS, and a feature row (12 chroma + log RMS, z-scored) for
    section novelty. bar_starts has bars + 1 times (seconds in the file).
    Both read the DC-blocked audio (dc_block), the take's and the cart's."""
    import librosa
    y, sr = librosa.load(str(audio), sr=22_050, mono=True)
    y = dc_block(y, sr).astype(np.float32)
    hop = 512
    chroma = librosa.feature.chroma_stft(y=y, sr=sr, hop_length=hop)
    rms = librosa.feature.rms(y=y, hop_length=hop)[0]
    fr = librosa.time_to_frames(np.asarray(bar_starts), sr=sr, hop_length=hop)
    bars = len(bar_starts) - 1
    feats, energy = np.zeros((bars, 13)), np.zeros(bars)
    for b in range(bars):
        # A bar that runs past the file's last frame reads what is there.
        a = min(max(0, fr[b]), chroma.shape[1] - 1)
        z = min(max(a + 1, fr[b + 1]), chroma.shape[1])
        c = chroma[:, a:z].mean(axis=1)
        feats[b, :12] = c / (np.linalg.norm(c) + 1e-9)
        energy[b] = float(rms[a:z].mean())
    le = np.log(energy + 1e-6)
    feats[:, 12] = (le - le.mean()) / (le.std() + 1e-9)
    return energy, feats


def novelty(feats: np.ndarray, half: int = 4) -> np.ndarray:
    """Checkerboard novelty (Foote) over the bar self-similarity: how much
    the `half` bars before each bar differ from the `half` bars from it."""
    n = len(feats)
    nov = np.zeros(n)
    if n < 2 * half + 1:
        return nov
    f = feats / (np.linalg.norm(feats, axis=1, keepdims=True) + 1e-9)
    ssm = f @ f.T
    k = np.ones((2 * half, 2 * half))
    k[:half, half:] = k[half:, :half] = -1
    for b in range(half, n - half + 1):
        nov[b] = (ssm[b - half:b + half, b - half:b + half] * k).sum()
    return nov


def boundaries(feats: np.ndarray, half: int = 4, min_gap: int = 4) -> list[int]:
    """Section starts: novelty peaks above mean + 1 std, min_gap bars apart."""
    nov = novelty(feats, half)
    core = nov[half:len(nov) - half + 1]
    if not len(core):
        return []
    thr = core.mean() + core.std()
    picks = []
    for b in np.argsort(-nov):
        if nov[b] <= thr:
            break
        if all(abs(b - p) >= min_gap for p in picks):
            picks.append(int(b))
    return sorted(picks)


def section_agreement(take_b: list[int], take_feats: np.ndarray, out_feats: np.ndarray,
                      half: int = SECTION_HALF) -> list[tuple[int, float]]:
    """Rule (c), a #1528 grokbot call: at each take section start b, does the
    console's harmony change the way the take's does? cos(dConsole, dTake),
    where d = the mean chroma of bars [b, b + half) minus that of
    [b - half, b). A 4-voice render's chroma moves with the melody every
    bar, so its novelty peaks say little; the direction of the change across
    the take's own boundary is what the console must follow. Bars past
    either end shrink the windows; an empty side scores 0."""
    n = min(len(take_feats), len(out_feats))
    out = []
    for b in take_b:
        lo, hi = max(0, b - half), min(n, b + half)
        if not (lo < b < hi):
            out.append((b, 0.0))
            continue
        dt = take_feats[b:hi, :12].mean(0) - take_feats[lo:b, :12].mean(0)
        dc = out_feats[b:hi, :12].mean(0) - out_feats[lo:b, :12].mean(0)
        den = float(np.linalg.norm(dt) * np.linalg.norm(dc))
        out.append((b, float(dt @ dc) / den if den > 1e-12 else 0.0))
    return out


def gate(name: str, grid: Grid, ref: dict, out: dict, take: Path,
         take_t0: float | None = None, fold_ok=lambda m: False,
         bass_fold_ok=lambda m: False, take_features=None) -> Verdict:
    """ref: lead [(t, midi)], drums [(t, cls)], duration.
    out: lead [(t, midi)], drums [(t, piece)], seconds, bars, features and
    rms (the console render's bar_features rows and per-bar RMS: section
    starts, and heard_r), gains (the gain the cart played each bar: loudness).
    take_features: (energy, feats) instead of reading `take` (tests). take_t0 is where
    the grid's time 0 falls in the take's audio file (default grid.t0)."""
    bars = grid.bars_spanning(ref["duration"])
    end = grid.t0 + bars * grid.bar_sec
    lead_ref = [(t, m) for t, m in ref["lead"] if grid.t0 - grid.row_sec / 2 <= t < end]
    drum_ref = [(t, c) for t, c in ref["drums"] if grid.t0 - DRUM_TOL <= t < end]
    hits = match_lead(lead_ref, sorted(out["lead"]), lead_tol(grid), fold_ok)
    out_drums = sorted((t, p) for t, p in out["drums"] if t < end)
    pairs = match_drums(drum_ref, out_drums)
    t0 = grid.t0 if take_t0 is None else take_t0
    if take_features is not None:
        energy, take_feats = take_features
    else:
        energy, take_feats = bar_features(take, [t0 + b * grid.bar_sec for b in range(bars + 1)])

    rows = [BarRow(b, 0, 0, 0, 0, 0, float(energy[b])) for b in range(bars)]
    # Bass is reported a bar at a time (lead's rule, its own range), not gated.
    bass_ref = [(t, m) for t, m in ref.get("bass", []) if grid.t0 - grid.row_sec / 2 <= t < end]
    bass_hits = match_lead(bass_ref, sorted(out.get("bass", [])), grid.row_sec, bass_fold_ok)

    def bar_of(t: float) -> int:
        return min(bars - 1, max(0, grid.bar_of(t + grid.row_sec / 2)))
    for (t, _), h in zip(lead_ref, hits):
        rows[bar_of(t)].lead_ref += 1
        rows[bar_of(t)].lead_hit += h
    for (t, _), h in zip(bass_ref, bass_hits):
        rows[bar_of(t)].bass_ref += 1
        rows[bar_of(t)].bass_hit += h
    for t, _ in drum_ref:
        rows[bar_of(t)].drum_ref += 1
    # A matched pair counts in one bar, its take onset's, so a pair across
    # a bar edge cannot lift one bar over 1 and sink the next.
    matched_out = {j for _, j in pairs}
    for i, _ in pairs:
        rows[bar_of(drum_ref[i][0])].drum_tp += 1
        rows[bar_of(drum_ref[i][0])].drum_out += 1
    for j, (t, _) in enumerate(out_drums):
        if j not in matched_out:
            rows[bar_of(t)].drum_out += 1

    lead_agg = sum(hits) / len(hits) if hits else 1.0
    n_out = len(out_drums)
    drum_f1 = 2 * len(pairs) / (len(drum_ref) + n_out) if drum_ref or n_out else 1.0
    agree = [TAKE_CLASS.get(drum_ref[i][1]) == PIECE_CLASS.get(out_drums[j][1])
             for i, j in pairs]
    drum_class = sum(agree) / len(agree) if agree else 1.0
    length_ratio = out["seconds"] / (ref["duration"] - grid.t0)

    # The apex: the loudest APEX_BARS-bar window of the take.
    w = min(APEX_BARS, bars)
    sums = np.convolve(energy, np.ones(w), mode="valid")
    a0 = int(np.argmax(sums))
    ar = sum(r.lead_ref for r in rows[a0:a0 + w])
    ah = sum(r.lead_hit for r in rows[a0:a0 + w])
    apex = (a0, a0 + w, ah / ar if ar else 1.0)

    # Section starts are harmony: chroma only (loudness is gated on its own
    # below). The take's boundaries are its chroma novelty peaks; the console
    # must change its harmony the same way across each (rule (c)).
    sections = section_agreement(boundaries(take_feats[:, :12]), take_feats[:, :12],
                                 np.asarray(out["features"])[:bars, :12])
    # Loudness, two rules. #1528's: the gain the cart PLAYED each bar, read
    # from its RAM, against the take's RMS; it proves the converter and the
    # per-bar reads. #1557's: what the render SOUNDS each bar (its DC-blocked
    # RMS) against the take's, so a gain nobody hears fails (heard_r).
    gains = np.asarray(out.get("gains", [])[:bars], dtype=float)
    heard = np.asarray(out["rms"][:bars], dtype=float)

    def corr(a, b):
        return float(np.corrcoef(a, b)[0, 1]) if a.std() > 0 and b.std() > 0 else 0.0
    loudness_r = corr(gains, energy) if len(gains) == bars else 0.0
    heard_r = corr(heard, energy)

    fails = []
    if lead_agg < LEAD_AGG:
        fails.append(f"lead aggregate {lead_agg:.3f} < {LEAD_AGG}")
    low = [r.bar for r in rows if r.lead < LEAD_BAR]
    if low:
        fails.append(f"lead bars < {LEAD_BAR}: {low}")
    pair = [r.bar for r, s in zip(rows, rows[1:]) if r.lead < LEAD_PAIR and s.lead < LEAD_PAIR]
    if pair:
        fails.append(f"lead: consecutive bars < {LEAD_PAIR} starting at {pair}")
    if apex[2] < LEAD_APEX:
        fails.append(f"lead apex bars {apex[0]}-{apex[1] - 1}: {apex[2]:.3f} < {LEAD_APEX}")
    if drum_f1 < DRUM_F1:
        fails.append(f"drum F1 {drum_f1:.3f} < {DRUM_F1}")
    low = [r.bar for r in rows if r.drum_f1 < DRUM_BAR]
    if low:
        fails.append(f"drum bars F1 < {DRUM_BAR}: {low}")
    pair = [r.bar for r, s in zip(rows, rows[1:]) if r.drum_f1 < DRUM_PAIR and s.drum_f1 < DRUM_PAIR]
    if pair:
        fails.append(f"drums: consecutive bars < {DRUM_PAIR} starting at {pair}")
    if drum_class < DRUM_CLASS:
        fails.append(f"drum class agreement {drum_class:.3f} < {DRUM_CLASS}")
    if length_ratio < LENGTH_MIN:
        fails.append(f"length ratio {length_ratio:.3f} < {LENGTH_MIN}")
    if LOUD_R_GATED and loudness_r < LOUD_R:
        fails.append(f"loudness: cart gain vs take RMS r {loudness_r:.3f} < {LOUD_R}")
    if heard_r < HEARD_R:
        fails.append(f"heard loudness: render RMS vs take RMS r {heard_r:.3f} < {HEARD_R}")
    if abs(out["bars"] - bars) > 1:
        fails.append(f"bar count {out['bars']} vs take {bars}")
    # Floored to 3 places so a printed value never reads as the threshold.
    off = ", ".join(f"{b}: {math.floor(c * 1000) / 1000:.3f}" for b, c in sections if c < SECTION_COS)
    if off:
        fails.append(f"take section changes the console does not follow (chroma-change cos < "
                     f"{SECTION_COS}): {{{off}}}")
    v = Verdict(name, rows, lead_agg, drum_f1, drum_class, length_ratio,
                (out["bars"], bars), apex, sections, loudness_r, fails)
    v.gains = [int(g) for g in gains]
    v.heard = [float(x) for x in heard]
    v.heard_r = heard_r
    v.bass_agg = sum(bass_hits) / len(bass_hits) if bass_hits else 1.0
    if "lead_skyline" in ref:
        sky = [(t, m) for t, m in ref["lead_skyline"] if grid.t0 - grid.row_sec / 2 <= t < end]
        sky_hits = match_lead(sky, sorted(out["lead"]), lead_tol(grid), fold_ok)
        v.lead_skyline = sum(sky_hits) / len(sky_hits) if sky_hits else 1.0
    return v


def write_csv(v: Verdict, path: Path) -> None:
    gains = v.gains or [""] * len(v.bars)
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["bar", "lead_ref", "lead_hit", "lead", "bass_ref", "bass_hit", "bass",
                    "drum_ref", "drum_out",
                    "drum_tp", "drum_f1", "take_rms", "console_rms", "cart_gain", "apex"])
        for r in v.bars:
            w.writerow([r.bar, r.lead_ref, r.lead_hit, f"{r.lead:.3f}", r.bass_ref,
                        r.bass_hit, f"{r.bass:.3f}", r.drum_ref,
                        r.drum_out, r.drum_tp, f"{r.drum_f1:.3f}", f"{r.energy:.5f}",
                        f"{v.heard[r.bar]:.5f}" if v.heard else "", gains[r.bar],
                        int(v.apex[0] <= r.bar < v.apex[1])])


def write_heatmap(v: Verdict, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    lead = [r.lead for r in v.bars]
    bass = [r.bass for r in v.bars]
    drum = [r.drum_f1 for r in v.bars]
    fig, ax = plt.subplots(figsize=(max(8, len(v.bars) * 0.18), 2.6))
    im = ax.imshow([lead, bass, drum], aspect="auto", cmap="RdYlGn", vmin=0.5, vmax=1.0,
                   interpolation="nearest")
    ax.set_yticks([0, 1, 2], ["lead", "bass (not gated)", "drums"])
    ax.set_xlabel("bar")
    ax.axvspan(v.apex[0] - 0.5, v.apex[1] - 0.5, ymin=0.92, ymax=1.0, color="black")
    for b, _ in v.sections:
        ax.axvline(b - 0.5, color="black", lw=0.6, ls=":")
    ax.set_title(f"{v.name}: lead {v.lead_agg:.3f}, bass {v.bass_agg:.3f}, "
                 f"drums F1 {v.drum_f1:.3f}, "
                 f"length {v.length_ratio:.3f}, loudness r {v.loudness_r:.3f} - "
                 f"{'PASS' if v.passed else 'FAIL'}", fontsize=9)
    fig.colorbar(im, ax=ax, fraction=0.02)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
