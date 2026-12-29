"""Board and interface estimates from supplied parameters. No simulation."""
import argparse
import json
from fractions import Fraction
from decimal import Decimal as D, DecimalException, localcontext


def number(text):
    try:
        x = D(text)
    except (DecimalException, ValueError):
        raise argparse.ArgumentTypeError("expected a number") from None
    if not x.is_finite() or "_" in text:
        raise argparse.ArgumentTypeError("expected a finite decimal")
    # Bound input precision and scale so exact-fit geometry and JSON numbers are reliable.
    if x and (abs(x.adjusted()) > 30 or len(x.as_tuple().digits) > 40):
        raise argparse.ArgumentTypeError("number outside supported precision or scale")
    return x or D(0)


def nonnegative(text):
    x = number(text)
    if x < 0:
        raise argparse.ArgumentTypeError("must be nonnegative")
    return x


def positive(text):
    x = nonnegative(text)
    if not x:
        raise argparse.ArgumentTypeError("must be positive")
    return x


def fields(*types):
    def parse(text):
        values = text.split(",")
        if len(values) != len(types):
            raise argparse.ArgumentTypeError(f"expected {len(types)} comma-separated values")
        return tuple(parse_one(v) for parse_one, v in zip(types, values))
    return parse


def copper(args):
    # Annealed Cu, rho20 = 1.7241e-8 ohm m, alpha20 = 0.00393 / K.
    # L(mm) / [w(mm) * t(um)] times 1e9*rho gives milliohms.
    if not -55 <= args.temp_c <= 200:
        raise ValueError("copper temperature outside this estimate's -55..200 C range")
    k = D("17.241") * (1 + D("0.00393") * (args.temp_c - 20))
    areas = [w * t / 1000 for _, w, t in args.section]
    smallest = min(areas)
    r = sum(k * length / (w * t) for length, w, t in args.section)
    return dict(mOhm=r, mV=r * args.amps, W=r * args.amps**2 / 1000,
                min_area_mm2=smallest, bottleneck_sections=[
                    i for i, a in enumerate(areas, 1) if a == smallest],
                scope="DC estimate only, uniform copper temperature, series traces only")


def escape(args):
    # N traces need N widths, N-1 gaps and two pad clearances.
    free = args.pitch - args.land - 2 * args.clearance
    count = max(0, int((free + args.gap) // (args.width + args.gap)))
    return dict(traces=count, usable_mm=free,
                scope="geometric upper bound only, ignores mask, vias and fanout")


def delay(args):
    a = sum(length * rate for length, rate in args.a) + args.fixed_a
    b = sum(length * rate for length, rate in args.b) + args.fixed_b
    return dict(a_ps=a, b_ps=b, skew_ps=abs(a - b), scope="flight time estimate only, no SI simulation")


def i2c(args):
    """One passive rail and one signal. Compare exact DC corners before serializing."""
    if args.vol_v >= args.vmax_v:
        raise ValueError("VOL must be below maximum pull-up voltage")
    if any(t >= 100 for _, t in args.pullup):
        raise ValueError("tolerance must be less than 100 percent")

    def equivalent(sign):
        conductance = sum(1/(Fraction(r)*(1+sign*Fraction(t)/100)) for r, t in args.pullup)
        return 1/conductance

    low, high = equivalent(-1), equivalent(1)
    headroom = Fraction(args.vmax_v)-Fraction(args.vol_v)
    rmin = headroom*1000/Fraction(args.sink_ma)
    sink = headroom*1000/low
    # 30% to 70% for a single pole, ohm * pF / 1000 -> ns.
    k = (D(7)/D(3)).ln()*args.cap_pf/1000
    rmax = args.rise_ns/k
    rise = k*D(high.numerator)/D(high.denominator)
    issues = []
    if rmin > Fraction(rmax):
        issues.append("no_window")
    if low < rmin:
        issues.append("sink")
    elif low == rmin:
        issues.append("sink_boundary")
    if rise > args.rise_ns:
        issues.append("rise")
    elif rise == args.rise_ns:
        issues.append("rise_boundary")
    return dict(signal=args.signal, pullups=len(args.pullup), low_ohm=low, high_ohm=high,
                allowed_min_ohm=rmin, allowed_max_ohm=rmax, sink_at_vol_ma=sink,
                sink_margin_ma=Fraction(args.sink_ma)-sink, rise_ns=rise,
                rise_margin_ns=args.rise_ns-rise, issues=issues,
                status="review" if issues else "positive_margins",
                scope="one passive rail, 30-70 percent RC, excludes leakage, buffers and logic thresholds")


def alias_band(args):
    """Fold a closed source range at every turning point of the alias map."""
    fs = args.sample_hz
    nyquist = fs / 2
    low, high = args.source_hz
    start, end = args.band_hz
    if low > high or start > end or end > nyquist:
        raise ValueError("order the bounds and keep the observed band in [0, fs/2]")
    if not 1 <= args.harmonics <= 64:
        raise ValueError("harmonics must be in 1..64")

    def folded(f):
        r = f % fs
        return min(r, fs-r)

    def interval(a, b):
        # Look for an interior k*fs (DC) or (k+1/2)*fs (Nyquist).
        x, y = sorted((folded(a), folded(b)))
        phase = a % fs
        if phase == 0 or b-a >= fs-phase:
            x = D(0)
        if b-a >= (nyquist+fs-phase) % fs:
            y = nyquist
        return x, y

    def hz(x):
        return format(x.normalize() if x else D(0), "f")

    rows, hits = [], []
    for h in range(1, args.harmonics+1):
        x, y = interval(h*low, h*high)
        overlap = max(x, start), min(y, end)
        hit = overlap[0] <= overlap[1]
        if hit:
            hits.append(h)
        rows.append(dict(harmonic=h, observed_hz=[hz(x), hz(y)],
                         overlap_hz=list(map(hz, overlap)) if hit else None,
                         includes_dc=x == 0, includes_nyquist=y == nyquist))
    return dict(sample_hz=hz(fs), source_hz=[hz(low), hz(high)], band_hz=[hz(start), hz(end)],
                rows=rows, in_band=hits, status="review" if hits else "outside_band",
                scope="uniform per-channel sample rate, possible frequencies only, no amplitude estimate")


def adc_settle(args):
    """Single-pole acquisition after a mux step. Only the selected window controls exit."""
    if not 1 <= args.bits <= 32 or not 0 <= args.step_fs <= 1:
        raise ValueError("bits must be 1..32 and step-fs in [0,1]")
    if args.budget_lsb >= 2**args.bits:
        raise ValueError("settling budget must be below the full input span")
    options = sorted(set([args.cycles, *args.alternatives]))
    if len(options) > 64:
        raise ValueError("at most 64 distinct sample settings")
    source = args.source_ohm
    if args.divider_ohm:
        top, bottom = args.divider_ohm
        source = top*bottom/(top+bottom)
    total = source + args.series_ohm + args.switch_ohm
    tau = total*args.sample_pf/D(1000000)  # ohm * pF -> microseconds
    initial = args.step_fs*2**args.bits
    required = tau*(initial/args.budget_lsb).ln() if initial > args.budget_lsb else D(0)

    def estimate(cycles):
        window = cycles/args.clock_mhz
        ratio = window/tau
        # For at most 32 bits, even a full-scale step is below 1e-75 LSB after 200 tau.
        tiny = initial > 0 and ratio >= 200
        residual = None if tiny else initial*(-ratio).exp() if initial else D(0)
        return dict(cycles=cycles, acquisition_us=window, margin_us=window-required,
                    residual_lsb=residual, residual_below_lsb=D("1e-75") if tiny else None,
                    meets_budget=window >= required)

    rows = [estimate(n) for n in options]
    selected = next(row for row in rows if row["cycles"] == args.cycles)
    return dict(source_ohm=source, total_ohm=total, tau_us=tau, initial_lsb=initial,
                budget_lsb=args.budget_lsb, required_us=required, selected=selected, options=rows,
                shortest_passing_cycles=next((r["cycles"] for r in rows if r["meets_budget"]), None),
                status="within_budget" if selected["meets_budget"] else "review",
                scope="single sampling capacitor, resistive drive, acquisition error only")


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = p.add_subparsers(dest="command", required=True)
    c = sub.add_parser("copper", allow_abbrev=False, help="DC, repeat sections for supply and return")
    c.add_argument("--amps", type=nonnegative, required=True)
    c.add_argument("--temp-c", type=number, required=True, help="copper, -55..200 C")
    c.add_argument("--section", type=fields(positive, positive, positive), action="append",
                   required=True, metavar="length_mm,width_mm,finished_um")
    e = sub.add_parser("escape", allow_abbrev=False, help="traces between equal lands, all dimensions in mm")
    for name in ("pitch", "land", "width", "clearance", "gap"):
        e.add_argument("--" + name, required=True,
                       type=nonnegative if name in ("clearance", "gap") else positive)
    d = sub.add_parser("delay", allow_abbrev=False, help="repeat segments, add via/package delays in ps")
    for path in ("a", "b"):
        d.add_argument("--" + path, type=fields(nonnegative, positive), required=True,
                       action="append", metavar="length_mm,ps_per_mm")
        d.add_argument("--fixed-" + path, type=nonnegative, default=D(0), metavar="ps")
    bus = sub.add_parser("i2c", allow_abbrev=False, help="one open-drain signal with passive pull-ups")
    bus.add_argument("--signal", required=True, choices=("SDA", "SCL"))
    for name in ("vmax-v", "vol-v", "sink-ma", "cap-pf", "rise-ns"):
        bus.add_argument("--"+name, required=True, type=positive)
    bus.add_argument("--pullup", type=fields(positive, nonnegative), action="append",
                     required=True, metavar="ohm,tolerance_percent")
    alias = sub.add_parser("alias-band", allow_abbrev=False, help="fold switching ripple into a sampled band")
    alias.add_argument("--sample-hz", type=positive, required=True, help="actual uniform rate of one channel")
    alias.add_argument("--source-hz", type=fields(positive, positive), required=True, metavar="min,max")
    alias.add_argument("--band-hz", type=fields(nonnegative, nonnegative), required=True, metavar="min,max")
    alias.add_argument("--harmonics", type=int, required=True, help="include orders 1 through N (1..64)")
    adc = sub.add_parser("adc-settle", allow_abbrev=False, help="check ADC acquisition after channel changes")
    source = adc.add_mutually_exclusive_group(required=True)
    source.add_argument("--source-ohm", type=nonnegative, help="Thevenin resistance before series resistor")
    source.add_argument("--divider-ohm", type=fields(positive, positive), metavar="top,bottom")
    adc.add_argument("--bits", type=int, required=True)
    for name in ("series-ohm", "switch-ohm", "sample-pf", "clock-mhz", "cycles", "step-fs", "budget-lsb"):
        adc.add_argument("--"+name, required=True,
                         type=nonnegative if name in ("series-ohm", "step-fs") else positive)
    adc.add_argument("--alternatives", nargs="+", type=positive, default=[], metavar="cycles")
    args = p.parse_args()
    try:
        with localcontext() as ctx:
            ctx.prec = 220
            result = {"copper": copper, "escape": escape, "delay": delay, "i2c": i2c,
                      "alias-band": alias_band, "adc-settle": adc_settle}[args.command](args)
        print(json.dumps(result, default=float, allow_nan=False, separators=(",", ":")))
        if result.get("status") == "review":
            raise SystemExit(1)
    except (ValueError, DecimalException, OverflowError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
