import argparse
import json
import math
import os
import re
import zipfile
from dataclasses import dataclass
from typing import Dict, Any, Optional, Tuple
from xml.sax.saxutils import escape as xml_escape

try:
    import matplotlib.pyplot as plt
except Exception:
    plt = None


_DECIMAL_RE = re.compile(r"[-+]?\d+\.\d+(?:[eE][-+]?\d+)?")


def round_report_decimals(text: str, digits: int = 3) -> str:
    def repl(match: re.Match[str]) -> str:
        return f"{float(match.group(0)):.{digits}f}"

    return _DECIMAL_RE.sub(repl, text)


def deg2rad(x: float) -> float:
    return x * math.pi / 180.0


def rankine_ka(phi_deg: float) -> float:
    phi = deg2rad(phi_deg)
    return math.tan(math.pi / 4.0 - phi / 2.0) ** 2


def rankine_kp(phi_deg: float) -> float:
    phi = deg2rad(phi_deg)
    return math.tan(math.pi / 4.0 + phi / 2.0) ** 2


@dataclass
class Inputs:
    H: float
    toe: float
    heel: float
    t_stem: float
    t_base: float
    gamma_s: float
    phi: float
    q: float
    gamma_c: float
    mu: float
    qa_allow: float
    fck: float
    fy: float
    phi_flex: float
    cover: float
    bar_dia: float
    include_passive: bool = False
    gamma_p: Optional[float] = None
    kp: Optional[float] = None
    fs_sliding_min: float = 1.5
    fs_overturning_min: float = 2.0
    require_no_tension: bool = True


@dataclass
class Results:
    Ka: float
    Pa: float
    N: float
    FS_sliding: float
    FS_overturning: float
    e: float
    qmax: float
    qmin: float
    As_stem: float
    As_heel: float
    As_toe: float


REQUIRED_KEYS = {
    "H",
    "toe",
    "heel",
    "t_stem",
    "t_base",
    "gamma_s",
    "phi",
    "q",
    "gamma_c",
    "mu",
    "qa_allow",
    "fck",
    "fy",
    "phi_flex",
    "cover",
    "bar_dia",
}


def load_inputs(path: str) -> Inputs:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    missing = REQUIRED_KEYS - set(data.keys())
    if missing:
        raise ValueError(f"Missing required inputs: {sorted(missing)}")
    return Inputs(**data)


def effective_depth(t: float, cover_mm: float, bar_dia_mm: float) -> float:
    # t in m, cover/bar in mm; return d in m
    return t - (cover_mm + bar_dia_mm / 2.0) / 1000.0


def solve_As_rect(
    Mu_kNm: float, b_m: float, d_m: float, fck_MPa: float, fy_MPa: float, phi_flex: float
) -> Tuple[float, Dict[str, float]]:
    # Convert to N, mm
    Mu = Mu_kNm * 1e6  # kN*m -> N*mm
    b = b_m * 1000.0
    d = d_m * 1000.0
    fck = fck_MPa
    fy = fy_MPa

    # Mn = As*fy*(d - a/2), a = As*fy/(0.85*fck*b)
    # phi*Mn >= Mu
    # Solve: phi*As*fy*(d - (As*fy)/(2*0.85*fck*b)) - Mu = 0
    A = -phi_flex * (fy ** 2) / (2.0 * 0.85 * fck * b)
    B = phi_flex * fy * d
    C = -Mu

    disc = B * B - 4.0 * A * C
    if disc < 0:
        raise ValueError("No real solution for As; increase section or reduce Mu")
    As1 = (-B + math.sqrt(disc)) / (2.0 * A)
    As2 = (-B - math.sqrt(disc)) / (2.0 * A)
    As = max(As1, As2)
    if As <= 0:
        raise ValueError("Invalid As solution; check inputs")
    details = {
        "Mu_kNm": Mu_kNm,
        "b_m": b_m,
        "d_m": d_m,
        "A": A,
        "B": B,
        "C": C,
        "disc": disc,
        "As_mm2": As,
    }
    return As, details  # mm^2


def compute_detailed(inputs: Inputs) -> Tuple[Results, Dict[str, Any]]:
    B = inputs.toe + inputs.heel + inputs.t_stem
    Ka = rankine_ka(inputs.phi)

    Pa_tri = 0.5 * Ka * inputs.gamma_s * inputs.H ** 2
    Pa_rect = Ka * inputs.q * inputs.H
    Pa = Pa_tri + Pa_rect

    # Vertical loads
    W_base = inputs.gamma_c * B * inputs.t_base
    W_stem = inputs.gamma_c * inputs.t_stem * inputs.H
    W_soil_heel = inputs.gamma_s * inputs.heel * inputs.H
    N = W_base + W_stem + W_soil_heel

    # Moments about toe
    x_base = B / 2.0
    x_stem = inputs.toe + inputs.t_stem / 2.0
    x_soil = inputs.toe + inputs.t_stem + inputs.heel / 2.0

    Mr = W_base * x_base + W_stem * x_stem + W_soil_heel * x_soil
    Mo = Pa_tri * (inputs.H / 3.0) + Pa_rect * (inputs.H / 2.0)

    # Passive
    Pp = 0.0
    if inputs.include_passive:
        gamma_p = inputs.gamma_p if inputs.gamma_p is not None else inputs.gamma_s
        kp = inputs.kp if inputs.kp is not None else rankine_kp(inputs.phi)
        Pp = 0.5 * kp * gamma_p * inputs.t_base ** 2

    FS_sliding = (inputs.mu * N + Pp) / Pa if Pa > 0 else float("inf")
    FS_overturning = Mr / Mo if Mo > 0 else float("inf")

    # Bearing
    x_res = (Mr - Mo) / N  # resultant from toe
    e = B / 2.0 - x_res
    qavg = N / B
    qmax = (N / B) * (1.0 + 6.0 * e / B)
    qmin = (N / B) * (1.0 - 6.0 * e / B)

    # Flexure
    d_stem = effective_depth(inputs.t_stem, inputs.cover, inputs.bar_dia)
    d_base = effective_depth(inputs.t_base, inputs.cover, inputs.bar_dia)

    # Simplified cantilever moments per 1 m length
    # Stem: at base, triangular earth pressure
    Mu_stem = Pa * inputs.H / 3.0  # kN*m per m

    # Heel/toe: soil and surcharge over heel, stem weight ignored for flexure
    q_heel = inputs.gamma_s * inputs.H + inputs.q
    Mu_heel = q_heel * inputs.heel ** 2 / 2.0

    # Toe: upward bearing as uniform (approx) against self-weight
    q_toe = N / B
    Mu_toe = q_toe * inputs.toe ** 2 / 2.0

    As_stem, stem_details = solve_As_rect(Mu_stem, 1.0, d_stem, inputs.fck, inputs.fy, inputs.phi_flex)
    As_heel, heel_details = solve_As_rect(Mu_heel, 1.0, d_base, inputs.fck, inputs.fy, inputs.phi_flex)
    As_toe, toe_details = solve_As_rect(Mu_toe, 1.0, d_base, inputs.fck, inputs.fy, inputs.phi_flex)

    details = {
        "geometry": {
            "B_m": B,
        },
        "earth_pressure": {
            "Ka": Ka,
            "Pa_tri_kN_per_m": Pa_tri,
            "Pa_rect_kN_per_m": Pa_rect,
            "Pa_kN_per_m": Pa,
        },
        "vertical_loads": {
            "W_base_kN_per_m": W_base,
            "W_stem_kN_per_m": W_stem,
            "W_soil_heel_kN_per_m": W_soil_heel,
            "N_kN_per_m": N,
        },
        "moments_about_toe": {
            "x_base_m": x_base,
            "x_stem_m": x_stem,
            "x_soil_m": x_soil,
            "Mr_kN_m_per_m": Mr,
            "Mo_kN_m_per_m": Mo,
        },
        "passive": {
            "include_passive": inputs.include_passive,
            "Pp_kN_per_m": Pp,
        },
        "stability": {
            "FS_sliding": FS_sliding,
            "FS_overturning": FS_overturning,
        },
        "bearing": {
            "x_res_from_toe_m": x_res,
            "eccentricity_m": e,
            "qavg_kPa": qavg,
            "qmax_kPa": qmax,
            "qmin_kPa": qmin,
        },
        "flexure": {
            "d_stem_m": d_stem,
            "d_base_m": d_base,
            "Mu_stem_kN_m_per_m": Mu_stem,
            "Mu_heel_kN_m_per_m": Mu_heel,
            "Mu_toe_kN_m_per_m": Mu_toe,
            "stem": stem_details,
            "heel": heel_details,
            "toe": toe_details,
        },
    }

    return Results(
        Ka=Ka,
        Pa=Pa,
        N=N,
        FS_sliding=FS_sliding,
        FS_overturning=FS_overturning,
        e=e,
        qmax=qmax,
        qmin=qmin,
        As_stem=As_stem,
        As_heel=As_heel,
        As_toe=As_toe,
    ), details


def format_report(inputs: Inputs, details: Dict[str, Any], results: Results) -> str:
    lines = []
    lines.append("CALCULATION REPORT")
    lines.append("")
    lines.append("Inputs")
    for k in sorted(inputs.__dict__.keys()):
        lines.append(f"- {k}: {getattr(inputs, k)}")
    lines.append("")

    ep = details["earth_pressure"]
    lines.append("Earth pressure (kN/m, m)")
    lines.append(f"- Ka = {ep['Ka']}")
    lines.append(f"- Pa_tri = 0.5*Ka*gamma_s*H^2 = {ep['Pa_tri_kN_per_m']} kN/m")
    lines.append(f"- Pa_rect = Ka*q*H = {ep['Pa_rect_kN_per_m']} kN/m")
    lines.append(f"- Pa = {ep['Pa_kN_per_m']} kN/m")
    lines.append("")

    vl = details["vertical_loads"]
    lines.append("Vertical loads (kN/m)")
    lines.append(f"- W_base = gamma_c*B*t_base = {vl['W_base_kN_per_m']} kN/m")
    lines.append(f"- W_stem = gamma_c*t_stem*H = {vl['W_stem_kN_per_m']} kN/m")
    lines.append(f"- W_soil_heel = gamma_s*heel*H = {vl['W_soil_heel_kN_per_m']} kN/m")
    lines.append(f"- N = {vl['N_kN_per_m']} kN/m")
    lines.append("")

    mm = details["moments_about_toe"]
    lines.append("Moments about toe (kN*m/m)")
    lines.append(f"- Mr = {mm['Mr_kN_m_per_m']} kN*m/m")
    lines.append(f"- Mo = {mm['Mo_kN_m_per_m']} kN*m/m")
    lines.append("")

    st = details["stability"]
    lines.append("Stability")
    lines.append(f"- FS_sliding = {st['FS_sliding']}")
    lines.append(f"- FS_overturning = {st['FS_overturning']}")
    lines.append("")

    br = details["bearing"]
    lines.append("Bearing (kPa, m)")
    lines.append(f"- x_res_from_toe = {br['x_res_from_toe_m']} m")
    lines.append(f"- e = {br['eccentricity_m']} m")
    lines.append(f"- qavg = {br['qavg_kPa']} kPa")
    lines.append(f"- qmax = {br['qmax_kPa']} kPa")
    lines.append(f"- qmin = {br['qmin_kPa']} kPa")
    lines.append("")

    fx = details["flexure"]
    lines.append("Flexure (kN*m/m, m, mm^2/m)")
    lines.append(f"- d_stem = {fx['d_stem_m']} m")
    lines.append(f"- d_base = {fx['d_base_m']} m")
    lines.append(f"- Mu_stem = {fx['Mu_stem_kN_m_per_m']} kN*m/m")
    lines.append(f"- Mu_heel = {fx['Mu_heel_kN_m_per_m']} kN*m/m")
    lines.append(f"- Mu_toe = {fx['Mu_toe_kN_m_per_m']} kN*m/m")
    lines.append("")
    for name in ["stem", "heel", "toe"]:
        sd = fx[name]
        lines.append(f"As solve ({name})")
        lines.append(f"- A = {sd['A']}")
        lines.append(f"- B = {sd['B']}")
        lines.append(f"- C = {sd['C']}")
        lines.append(f"- disc = {sd['disc']}")
        lines.append(f"- As = {sd['As_mm2']} mm^2/m")
        lines.append("")

    lines.append("Summary")
    lines.append(f"- FS_sliding = {results.FS_sliding}")
    lines.append(f"- FS_overturning = {results.FS_overturning}")
    lines.append(f"- qmax = {results.qmax} kPa")
    lines.append(f"- qmin = {results.qmin} kPa")
    lines.append(f"- As_stem = {results.As_stem} mm^2/m")
    lines.append(f"- As_heel = {results.As_heel} mm^2/m")
    lines.append(f"- As_toe = {results.As_toe} mm^2/m")
    return round_report_decimals("\n".join(lines), 3)


def evaluate_criteria(inputs: Inputs, results: Results, B: float) -> Dict[str, Any]:
    checks = {
        "sliding": results.FS_sliding >= inputs.fs_sliding_min,
        "overturning": results.FS_overturning >= inputs.fs_overturning_min,
        "bearing": results.qmax <= inputs.qa_allow,
    }
    if inputs.require_no_tension:
        checks["no_tension"] = abs(results.e) <= B / 6.0 and results.qmin >= 0.0
    else:
        checks["no_tension"] = None
    return checks


def format_markdown_report(inputs: Inputs, details: Dict[str, Any], results: Results) -> str:
    B = details["geometry"]["B_m"]
    checks = evaluate_criteria(inputs, results, B)
    ep = details["earth_pressure"]
    vl = details["vertical_loads"]
    mm = details["moments_about_toe"]
    br = details["bearing"]
    fx = details["flexure"]
    pp = details["passive"]
    lines = []
    lines.append("# 역T형 옹벽 계산 레포트")
    lines.append("")
    lines.append("## 입력값 (단위 포함)")
    lines.append(f"- H: {inputs.H} m (옹벽 높이)")
    lines.append(f"- toe: {inputs.toe} m")
    lines.append(f"- heel: {inputs.heel} m")
    lines.append(f"- t_stem: {inputs.t_stem} m")
    lines.append(f"- t_base: {inputs.t_base} m")
    lines.append(f"- gamma_s: {inputs.gamma_s} kN/m^3")
    lines.append(f"- phi: {inputs.phi} deg")
    lines.append(f"- q: {inputs.q} kPa")
    lines.append(f"- gamma_c: {inputs.gamma_c} kN/m^3")
    lines.append(f"- mu: {inputs.mu}")
    lines.append(f"- qa_allow: {inputs.qa_allow} kPa")
    lines.append(f"- fck: {inputs.fck} MPa")
    lines.append(f"- fy: {inputs.fy} MPa")
    lines.append(f"- phi_flex: {inputs.phi_flex}")
    lines.append(f"- cover: {inputs.cover} mm")
    lines.append(f"- bar_dia: {inputs.bar_dia} mm")
    lines.append(f"- fs_sliding_min: {inputs.fs_sliding_min}")
    lines.append(f"- fs_overturning_min: {inputs.fs_overturning_min}")
    lines.append(f"- require_no_tension: {inputs.require_no_tension}")
    lines.append("")
    lines.append("## 단계별 계산 상세")

    def _split_eq(expr: str) -> Tuple[Optional[str], str]:
        if "=" not in expr:
            return None, expr.strip()
        left, right = expr.split("=", 1)
        return left.strip(), right.strip()

    def add_calc(title: str, formula: str, substitution: str, result: str) -> None:
        lines.append(f"### {title}")
        lhs_f, rhs_f = _split_eq(formula)
        lhs_s, rhs_s = _split_eq(substitution)
        lhs_r, rhs_r = _split_eq(result)

        if lhs_f:
            sub_text = rhs_s if lhs_s == lhs_f else substitution.strip()
            res_text = rhs_r if lhs_r == lhs_f else result.strip()
            lines.append(f"{lhs_f} = {rhs_f} = {sub_text} = {res_text}")
        else:
            lines.append(f"{formula.strip()} = {substitution.strip()} = {result.strip()}")
        lines.append("")

    add_calc(
        "기초 폭 B",
        "B = toe + heel + t_stem",
        f"B = {inputs.toe} + {inputs.heel} + {inputs.t_stem}",
        f"B = {B} m",
    )
    add_calc(
        "주동토압계수 Ka",
        "Ka = tan(45 - phi/2)^2",
        f"Ka = tan(45 - {inputs.phi}/2)^2",
        f"Ka = {ep['Ka']}",
    )
    add_calc(
        "삼각분포 주동토압 Pa_tri",
        "Pa_tri = 0.5 * Ka * gamma_s * H^2",
        f"Pa_tri = 0.5 * {ep['Ka']} * {inputs.gamma_s} * {inputs.H}^2",
        f"Pa_tri = {ep['Pa_tri_kN_per_m']} kN/m",
    )
    add_calc(
        "상재하중 토압 Pa_rect",
        "Pa_rect = Ka * q * H",
        f"Pa_rect = {ep['Ka']} * {inputs.q} * {inputs.H}",
        f"Pa_rect = {ep['Pa_rect_kN_per_m']} kN/m",
    )
    add_calc(
        "총 수평토압 Pa",
        "Pa = Pa_tri + Pa_rect",
        f"Pa = {ep['Pa_tri_kN_per_m']} + {ep['Pa_rect_kN_per_m']}",
        f"Pa = {ep['Pa_kN_per_m']} kN/m",
    )

    add_calc(
        "기초 자중 W_base",
        "W_base = gamma_c * B * t_base",
        f"W_base = {inputs.gamma_c} * {B} * {inputs.t_base}",
        f"W_base = {vl['W_base_kN_per_m']} kN/m",
    )
    add_calc(
        "벽체 자중 W_stem",
        "W_stem = gamma_c * t_stem * H",
        f"W_stem = {inputs.gamma_c} * {inputs.t_stem} * {inputs.H}",
        f"W_stem = {vl['W_stem_kN_per_m']} kN/m",
    )
    add_calc(
        "힐 상부 토사중량 W_soil_heel",
        "W_soil_heel = gamma_s * heel * H",
        f"W_soil_heel = {inputs.gamma_s} * {inputs.heel} * {inputs.H}",
        f"W_soil_heel = {vl['W_soil_heel_kN_per_m']} kN/m",
    )
    add_calc(
        "총 연직하중 N",
        "N = W_base + W_stem + W_soil_heel",
        f"N = {vl['W_base_kN_per_m']} + {vl['W_stem_kN_per_m']} + {vl['W_soil_heel_kN_per_m']}",
        f"N = {vl['N_kN_per_m']} kN/m",
    )
    add_calc(
        "레버암 x_base",
        "x_base = B/2",
        f"x_base = {B}/2",
        f"x_base = {mm['x_base_m']} m",
    )
    add_calc(
        "레버암 x_stem",
        "x_stem = toe + t_stem/2",
        f"x_stem = {inputs.toe} + {inputs.t_stem}/2",
        f"x_stem = {mm['x_stem_m']} m",
    )
    add_calc(
        "레버암 x_soil",
        "x_soil = toe + t_stem + heel/2",
        f"x_soil = {inputs.toe} + {inputs.t_stem} + {inputs.heel}/2",
        f"x_soil = {mm['x_soil_m']} m",
    )

    add_calc(
        "저항모멘트 Mr (토우 기준)",
        "Mr = W_base*x_base + W_stem*x_stem + W_soil_heel*x_soil",
        (
            f"Mr = {vl['W_base_kN_per_m']}*{mm['x_base_m']} + "
            f"{vl['W_stem_kN_per_m']}*{mm['x_stem_m']} + "
            f"{vl['W_soil_heel_kN_per_m']}*{mm['x_soil_m']}"
        ),
        f"Mr = {mm['Mr_kN_m_per_m']} kN*m/m",
    )
    add_calc(
        "전도모멘트 Mo (토우 기준)",
        "Mo = Pa_tri*(H/3) + Pa_rect*(H/2)",
        f"Mo = {ep['Pa_tri_kN_per_m']}*({inputs.H}/3) + {ep['Pa_rect_kN_per_m']}*({inputs.H}/2)",
        f"Mo = {mm['Mo_kN_m_per_m']} kN*m/m",
    )
    add_calc(
        "수동저항 Pp",
        "Pp = 0.5 * Kp * gamma_p * t_base^2 (include_passive=True일 때만)",
        (
            f"Pp = {'0.5*Kp*gamma_p*t_base^2' if inputs.include_passive else '0'} "
            f"(include_passive={inputs.include_passive})"
        ),
        f"Pp = {pp['Pp_kN_per_m']} kN/m",
    )

    add_calc(
        "활동 안전율 FS_sliding",
        "FS_sliding = (mu*N + Pp) / Pa",
        f"FS_sliding = ({inputs.mu}*{vl['N_kN_per_m']} + {pp['Pp_kN_per_m']}) / {ep['Pa_kN_per_m']}",
        f"FS_sliding = {results.FS_sliding}",
    )
    add_calc(
        "전도 안전율 FS_overturning",
        "FS_overturning = Mr / Mo",
        f"FS_overturning = {mm['Mr_kN_m_per_m']} / {mm['Mo_kN_m_per_m']}",
        f"FS_overturning = {results.FS_overturning}",
    )

    add_calc(
        "합력 작용점 x_res",
        "x_res = (Mr - Mo) / N",
        f"x_res = ({mm['Mr_kN_m_per_m']} - {mm['Mo_kN_m_per_m']}) / {vl['N_kN_per_m']}",
        f"x_res = {br['x_res_from_toe_m']} m",
    )
    add_calc(
        "편심 e",
        "e = B/2 - x_res",
        f"e = {B}/2 - {br['x_res_from_toe_m']}",
        f"e = {br['eccentricity_m']} m",
    )
    add_calc(
        "평균지반반력 qavg",
        "qavg = N/B",
        f"qavg = {vl['N_kN_per_m']} / {B}",
        f"qavg = {br['qavg_kPa']} kPa",
    )
    add_calc(
        "최대지반반력 qmax",
        "qmax = (N/B) * (1 + 6e/B)",
        f"qmax = ({vl['N_kN_per_m']}/{B}) * (1 + 6*{br['eccentricity_m']}/{B})",
        f"qmax = {br['qmax_kPa']} kPa",
    )
    add_calc(
        "최소지반반력 qmin",
        "qmin = (N/B) * (1 - 6e/B)",
        f"qmin = ({vl['N_kN_per_m']}/{B}) * (1 - 6*{br['eccentricity_m']}/{B})",
        f"qmin = {br['qmin_kPa']} kPa",
    )

    add_calc(
        "유효깊이 d_stem",
        "d_stem = t_stem - (cover + bar_dia/2)/1000",
        f"d_stem = {inputs.t_stem} - ({inputs.cover} + {inputs.bar_dia}/2)/1000",
        f"d_stem = {fx['d_stem_m']} m",
    )
    add_calc(
        "유효깊이 d_base",
        "d_base = t_base - (cover + bar_dia/2)/1000",
        f"d_base = {inputs.t_base} - ({inputs.cover} + {inputs.bar_dia}/2)/1000",
        f"d_base = {fx['d_base_m']} m",
    )
    add_calc(
        "힐 등분포하중 q_heel",
        "q_heel = gamma_s*H + q",
        f"q_heel = {inputs.gamma_s}*{inputs.H} + {inputs.q}",
        f"q_heel = {inputs.gamma_s * inputs.H + inputs.q} kPa",
    )
    add_calc(
        "토우 등분포상향하중 q_toe",
        "q_toe = N/B",
        f"q_toe = {vl['N_kN_per_m']} / {B}",
        f"q_toe = {vl['N_kN_per_m'] / B} kPa",
    )
    add_calc(
        "벽체 휨모멘트 Mu_stem",
        "Mu_stem = Pa * H / 3",
        f"Mu_stem = {ep['Pa_kN_per_m']} * {inputs.H} / 3",
        f"Mu_stem = {fx['Mu_stem_kN_m_per_m']} kN*m/m",
    )
    add_calc(
        "힐 휨모멘트 Mu_heel",
        "Mu_heel = (gamma_s*H + q) * heel^2 / 2",
        f"Mu_heel = ({inputs.gamma_s}*{inputs.H} + {inputs.q}) * {inputs.heel}^2 / 2",
        f"Mu_heel = {fx['Mu_heel_kN_m_per_m']} kN*m/m",
    )
    add_calc(
        "토우 휨모멘트 Mu_toe",
        "Mu_toe = (N/B) * toe^2 / 2",
        f"Mu_toe = ({vl['N_kN_per_m']}/{B}) * {inputs.toe}^2 / 2",
        f"Mu_toe = {fx['Mu_toe_kN_m_per_m']} kN*m/m",
    )

    for name, label in [("stem", "벽체"), ("heel", "힐"), ("toe", "토우")]:
        sd = fx[name]
        A = sd["A"]
        Bq = sd["B"]
        C = sd["C"]
        disc = sd["disc"]
        root_disc = math.sqrt(disc)
        as1 = (-Bq + root_disc) / (2.0 * A)
        as2 = (-Bq - root_disc) / (2.0 * A)
        as_sel = max(as1, as2)
        add_calc(
            f"{label} 철근량 As 계수",
            "A=-phi*fy^2/(2*0.85*fck*b), B=phi*fy*d, C=-Mu",
            (
                f"A={A}, B={Bq}, C={C}, "
                f"disc=B^2-4AC={disc}"
            ),
            f"A*As^2 + B*As + C = 0",
        )
        add_calc(
            f"{label} 철근량 As 근의공식",
            "As = (-B ± sqrt(B^2-4AC)) / (2A)",
            (
                f"As1 = (-{Bq} + sqrt({disc}))/(2*{A}), "
                f"As2 = (-{Bq} - sqrt({disc}))/(2*{A})"
            ),
            (
                f"As1 = {as1} mm^2/m, As2 = {as2} mm^2/m, "
                f"선정 As(양의 해) = {as_sel} mm^2/m"
            ),
        )

    lines.append("## 기준 만족 여부")
    lines.append(
        f"- 활동: FS_sliding >= {inputs.fs_sliding_min} "
        f"-> {results.FS_sliding} {'적합' if checks['sliding'] else '부적합'}"
    )
    lines.append(
        f"- 전도: FS_overturning >= {inputs.fs_overturning_min} "
        f"-> {results.FS_overturning} {'적합' if checks['overturning'] else '부적합'}"
    )
    lines.append(
        f"- 지지력: qmax <= {inputs.qa_allow} "
        f"-> {results.qmax} {'적합' if checks['bearing'] else '부적합'}"
    )
    if checks["no_tension"] is None:
        lines.append("- 무인장 조건: 생략")
    else:
        lines.append(
            f"- 무인장: |e|<=B/6 and qmin>=0 "
            f"-> |e|={abs(results.e)}, B/6={B/6}, qmin={results.qmin} "
            f"{'적합' if checks['no_tension'] else '부적합'}"
        )
    lines.append("")
    lines.append("## 요약")
    lines.append(f"- FS_sliding = {results.FS_sliding}")
    lines.append(f"- FS_overturning = {results.FS_overturning}")
    lines.append(f"- qmax = {results.qmax} kPa")
    lines.append(f"- qmin = {results.qmin} kPa")
    lines.append(f"- As_stem = {results.As_stem} mm^2/m")
    lines.append(f"- As_heel = {results.As_heel} mm^2/m")
    lines.append(f"- As_toe = {results.As_toe} mm^2/m")
    return round_report_decimals("\n".join(lines), 3)


def _escape_rtf(text: str) -> str:
    escaped = []
    for ch in text:
        if ch == "\\":
            escaped.append(r"\\")
        elif ch == "{":
            escaped.append(r"\{")
        elif ch == "}":
            escaped.append(r"\}")
        elif ch == "\t":
            escaped.append(r"\tab ")
        else:
            code = ord(ch)
            if code <= 0x7F:
                escaped.append(ch)
            else:
                if code > 32767:
                    code -= 65536
                escaped.append(rf"\u{code}?")
    return "".join(escaped)


_FRAC_RE = re.compile(r"([A-Za-z0-9_.-]+)\s*/\s*([A-Za-z0-9_.-]+)")


def _looks_like_formula_line(line: str) -> bool:
    if "=" not in line:
        return False
    if line.startswith("- ") or line.startswith("#"):
        return False
    return any(op in line for op in ["+", "-", "*", "/", "^", "=", "(", ")"])


def _rtf_eq_fraction(num: str, den: str) -> str:
    # Legacy Word EQ field: stacked fraction in 2D layout.
    return "{\\field{\\*\\fldinst EQ \\f(" + _escape_rtf(num) + "," + _escape_rtf(den) + ")}{\\fldrslt }}"


def _escape_formula_segment(text: str) -> str:
    escaped = _escape_rtf(text)
    # Render powers with raised digits.
    return re.sub(r"\^([0-9]+)", r"{\\super \1\\nosupersub}", escaped)


def _to_rtf_formula_line(line: str) -> str:
    parts = []
    pos = 0
    for m in _FRAC_RE.finditer(line):
        parts.append(_escape_formula_segment(line[pos:m.start()]))
        parts.append(_rtf_eq_fraction(m.group(1), m.group(2)))
        pos = m.end()
    parts.append(_escape_formula_segment(line[pos:]))
    return "".join(parts)


def _omml_run(text: str) -> str:
    return f'<m:r><m:t xml:space="preserve">{xml_escape(text)}</m:t></m:r>'


def _omml_fraction(num: str, den: str) -> str:
    return f"<m:f><m:num>{_omml_text_expr(num)}</m:num><m:den>{_omml_text_expr(den)}</m:den></m:f>"


_SUP_RE = re.compile(r"([A-Za-z0-9_.()]+)\^([A-Za-z0-9+-]+)")


def _omml_sup(base: str, exp: str) -> str:
    return (
        "<m:sSup>"
        f"<m:e>{_omml_run(base)}</m:e>"
        f"<m:sup>{_omml_run(exp)}</m:sup>"
        "</m:sSup>"
    )


def _omml_text_expr(text: str) -> str:
    parts = []
    pos = 0
    for m in _SUP_RE.finditer(text):
        if m.start() > pos:
            parts.append(_omml_run(text[pos:m.start()]))
        parts.append(_omml_sup(m.group(1), m.group(2)))
        pos = m.end()
    if pos < len(text):
        parts.append(_omml_run(text[pos:]))
    if not parts:
        parts.append(_omml_run(text))
    return "".join(parts)


def _omml_from_formula_line(line: str) -> str:
    parts = []
    pos = 0
    for m in _FRAC_RE.finditer(line):
        if m.start() > pos:
            parts.append(_omml_text_expr(line[pos:m.start()]))
        parts.append(_omml_fraction(m.group(1), m.group(2)))
        pos = m.end()
    if pos < len(line):
        parts.append(_omml_text_expr(line[pos:]))
    if not parts:
        parts.append(_omml_text_expr(line))
    return "<w:p><m:oMathPara><m:oMath>" + "".join(parts) + "</m:oMath></m:oMathPara></w:p>"


def _w_paragraph_text(text: str, bold: bool = False) -> str:
    if not text:
        return "<w:p/>"
    rpr = "<w:rPr><w:b/></w:rPr>" if bold else ""
    return (
        "<w:p><w:r>"
        + rpr
        + f'<w:t xml:space="preserve">{xml_escape(text)}</w:t>'
        + "</w:r></w:p>"
    )


def _image_paragraph_xml(rid: str, cx: int, cy: int) -> str:
    return (
        "<w:p><w:r><w:drawing>"
        '<wp:inline distT="0" distB="0" distL="0" distR="0">'
        f'<wp:extent cx="{cx}" cy="{cy}"/>'
        '<wp:docPr id="1" name="Section Drawing"/>'
        "<wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect=\"1\"/></wp:cNvGraphicFramePr>"
        "<a:graphic><a:graphicData uri=\"http://schemas.openxmlformats.org/drawingml/2006/picture\">"
        "<pic:pic>"
        "<pic:nvPicPr><pic:cNvPr id=\"0\" name=\"section.png\"/><pic:cNvPicPr/></pic:nvPicPr>"
        f"<pic:blipFill><a:blip r:embed=\"{rid}\"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>"
        "<pic:spPr><a:xfrm><a:off x=\"0\" y=\"0\"/>"
        f"<a:ext cx=\"{cx}\" cy=\"{cy}\"/></a:xfrm>"
        "<a:prstGeom prst=\"rect\"><a:avLst/></a:prstGeom></pic:spPr>"
        "</pic:pic>"
        "</a:graphicData></a:graphic>"
        "</wp:inline>"
        "</w:drawing></w:r></w:p>"
    )


def write_docx_report(md_report: str, image_path: Optional[str], out_path: str) -> None:
    body_parts = []
    inserted_title_image = False
    image_rid = "rId1" if image_path else None

    image_par = ""
    if image_path:
        w_px, h_px = _png_dimensions(image_path)
        # 96dpi px -> EMU
        cx = w_px * 9525
        cy = h_px * 9525
        max_cx = int(6.5 * 914400)  # 6.5 in
        if cx > max_cx:
            scale = max_cx / float(cx)
            cx = int(cx * scale)
            cy = int(cy * scale)
        image_par = _image_paragraph_xml(image_rid, cx, cy)

    for raw in md_report.splitlines():
        line = raw.strip()
        if not line:
            body_parts.append("<w:p/>")
            continue
        if line.startswith("#"):
            title = line.lstrip("#").strip()
            body_parts.append(_w_paragraph_text(title, bold=True))
            if image_par and not inserted_title_image:
                body_parts.append(image_par)
                inserted_title_image = True
            continue
        if _looks_like_formula_line(line):
            body_parts.append(_omml_from_formula_line(line))
        else:
            body_parts.append(_w_paragraph_text(line))

    if image_par and not inserted_title_image:
        body_parts.append(image_par)

    body_parts.append(
        "<w:sectPr>"
        "<w:pgSz w:w=\"11906\" w:h=\"16838\"/>"
        "<w:pgMar w:top=\"1440\" w:right=\"1440\" w:bottom=\"1440\" w:left=\"1440\" w:header=\"708\" w:footer=\"708\" w:gutter=\"0\"/>"
        "</w:sectPr>"
    )

    document_xml = (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<w:document "
        "xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\" "
        "xmlns:r=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships\" "
        "xmlns:wp=\"http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing\" "
        "xmlns:a=\"http://schemas.openxmlformats.org/drawingml/2006/main\" "
        "xmlns:pic=\"http://schemas.openxmlformats.org/drawingml/2006/picture\" "
        "xmlns:m=\"http://schemas.openxmlformats.org/officeDocument/2006/math\">"
        "<w:body>"
        + "".join(body_parts)
        + "</w:body></w:document>"
    )

    root_rels = (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">"
        "<Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" Target=\"word/document.xml\"/>"
        "</Relationships>"
    )

    if image_path:
        doc_rels = (
            "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
            "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">"
            "<Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/image\" Target=\"media/image1.png\"/>"
            "</Relationships>"
        )
    else:
        doc_rels = (
            "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
            "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\"></Relationships>"
        )

    content_types = (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">"
        "<Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/>"
        "<Default Extension=\"xml\" ContentType=\"application/xml\"/>"
        "<Default Extension=\"png\" ContentType=\"image/png\"/>"
        "<Override PartName=\"/word/document.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml\"/>"
        "</Types>"
    )

    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("word/document.xml", document_xml)
        zf.writestr("word/_rels/document.xml.rels", doc_rels)
        if image_path:
            zf.write(image_path, "word/media/image1.png")


def _png_dimensions(path: str) -> Tuple[int, int]:
    with open(path, "rb") as f:
        head = f.read(24)
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Not a valid PNG file: {path}")
    width = int.from_bytes(head[16:20], "big")
    height = int.from_bytes(head[20:24], "big")
    return width, height


def _rtf_pict_from_png(path: str) -> str:
    with open(path, "rb") as f:
        png_bytes = f.read()
    w_px, h_px = _png_dimensions(path)

    # Approximate 96 dpi conversion and fit to ~6.5 in width.
    picwgoal = w_px * 15
    pichgoal = h_px * 15
    max_w_goal = 9360
    if picwgoal > max_w_goal:
        scale = max_w_goal / float(picwgoal)
        picwgoal = int(picwgoal * scale)
        pichgoal = int(pichgoal * scale)

    hex_data = png_bytes.hex().upper()
    hex_lines = [hex_data[i : i + 128] for i in range(0, len(hex_data), 128)]
    pict_header = (
        r"{\pict\pngblip"
        + rf"\picw{w_px}\pich{h_px}\picwgoal{picwgoal}\pichgoal{pichgoal}"
    )
    return "\n".join([pict_header] + hex_lines + ["}"])


def format_doc_report(md_report: str, image_path: Optional[str]) -> str:
    lines = [
        r"{\rtf1\ansi\deff0",
        r"{\fonttbl{\f0 Calibri;}}",
        r"\f0\fs22",
    ]
    inserted_title_image = False

    for raw in md_report.splitlines():
        line = raw.strip()
        if not line:
            lines.append(r"\par")
            continue
        if line.startswith("#"):
            title = line.lstrip("#").strip()
            lines.append(r"{\b " + _escape_rtf(title) + r"}\par")
            if not inserted_title_image and image_path:
                lines.append(_rtf_pict_from_png(image_path))
                lines.append(r"\par")
                inserted_title_image = True
        else:
            if _looks_like_formula_line(line):
                lines.append(_to_rtf_formula_line(line) + r"\par")
            else:
                lines.append(_escape_rtf(line) + r"\par")

    if image_path and not inserted_title_image:
        lines.append(_rtf_pict_from_png(image_path))
        lines.append(r"\par")

    lines.append("}")
    return "\n".join(lines)


def draw(inputs: Inputs, out_path: str) -> None:
    if plt is None:
        raise RuntimeError("matplotlib is required for drawing")

    B = inputs.toe + inputs.heel + inputs.t_stem

    fig, ax = plt.subplots(figsize=(8, 4))

    def dim_h(x0: float, x1: float, y: float, text: str) -> None:
        ax.annotate(
            "",
            xy=(x0, y),
            xytext=(x1, y),
            arrowprops=dict(arrowstyle="<->", linewidth=1),
        )
        ax.text((x0 + x1) / 2.0, y + 0.05, text, ha="center", va="bottom")

    def dim_v(x: float, y0: float, y1: float, text: str) -> None:
        ax.annotate(
            "",
            xy=(x, y0),
            xytext=(x, y1),
            arrowprops=dict(arrowstyle="<->", linewidth=1),
        )
        ax.text(x + 0.05, (y0 + y1) / 2.0, text, ha="left", va="center", rotation=90)

    # Base
    ax.add_patch(plt.Rectangle((0, 0), B, inputs.t_base, fill=False, linewidth=2))

    # Stem
    stem_x = inputs.toe
    ax.add_patch(plt.Rectangle((stem_x, inputs.t_base), inputs.t_stem, inputs.H, fill=False, linewidth=2))

    # Ground line
    ax.plot([stem_x + inputs.t_stem, B], [inputs.t_base + inputs.H, inputs.t_base + inputs.H], "k--", linewidth=1)

    # Dimension lines
    dim_h(0, inputs.toe, -0.3, f"toe = {inputs.toe} m")
    dim_h(inputs.toe + inputs.t_stem, B, -0.3, f"heel = {inputs.heel} m")
    dim_h(0, B, -0.6, f"B = {B} m")
    dim_h(stem_x, stem_x + inputs.t_stem, inputs.t_base + inputs.H + 0.2, f"t_stem = {inputs.t_stem} m")
    dim_v(stem_x - 0.3, inputs.t_base, inputs.t_base + inputs.H, f"H = {inputs.H} m")
    dim_v(B + 0.3, 0, inputs.t_base, f"t_base = {inputs.t_base} m")

    ax.set_aspect("equal")
    ax.set_xlim(-0.7, B + 0.9)
    ax.set_ylim(-0.9, inputs.t_base + inputs.H + 0.7)
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, help="Input JSON path")
    parser.add_argument("--out", required=False, help="Output JSON path")
    parser.add_argument("--report", required=False, help="Report output path")
    parser.add_argument(
        "--report-format",
        required=False,
        default="md",
        choices=["md", "doc"],
        help="Report format: md or doc (doc uses .docx with OMML 2D equations)",
    )
    parser.add_argument("--draw", required=False, help="Output PNG path")
    args = parser.parse_args()

    inputs = load_inputs(args.input)
    results, details = compute_detailed(inputs)
    report = format_report(inputs, details, results)
    md_report = format_markdown_report(inputs, details, results)

    summary = {
        "Ka": results.Ka,
        "Pa_kN_per_m": results.Pa,
        "N_kN_per_m": results.N,
        "FS_sliding": results.FS_sliding,
        "FS_overturning": results.FS_overturning,
        "eccentricity_m": results.e,
        "qmax_kPa": results.qmax,
        "qmin_kPa": results.qmin,
        "As_stem_mm2_per_m": results.As_stem,
        "As_heel_mm2_per_m": results.As_heel,
        "As_toe_mm2_per_m": results.As_toe,
    }

    print(report)
    print("")
    print(json.dumps({"summary": summary, "steps": details}, indent=2))

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump({"summary": summary, "steps": details}, f, indent=2)

    drew_path = None
    if args.draw:
        draw(inputs, args.draw)
        drew_path = args.draw

    if args.report:
        if args.report_format == "md":
            with open(args.report, "w", encoding="utf-8") as f:
                f.write(md_report)
        else:
            image_path = drew_path
            if image_path is None:
                root, _ = os.path.splitext(args.report)
                image_path = f"{root}_section.png"
                draw(inputs, image_path)
                drew_path = image_path
            out_docx = args.report
            if out_docx.lower().endswith(".doc"):
                out_docx = out_docx + "x"
            if not out_docx.lower().endswith(".docx"):
                out_docx = out_docx + ".docx"
            write_docx_report(md_report, image_path, out_docx)
            if out_docx != args.report:
                print(f"[report] 2D equation report saved as: {out_docx}")


if __name__ == "__main__":
    main()
