"""Least-squares growth fits (Section 7.3 of the statement), standard library only.

  power       (log-log):  ln y = a + b ln x   ->  y = e^a * x^b        slope b = the exponent
  exponential (semi-log): ln y = a + b x      ->  y = e^a * base^x     base = e^b

Reported for every fit:
  * the slope b (power) or base e^b (exponential);
  * its 95 % confidence interval: b +- t(0.975, n - 2) * SE(b), SE(b) = sqrt(SSE / (n - 2) / Sxx),
    with SSE and Sxx taken in the transformed (log) coordinates; for the exponential model the
    interval of the base is (e^lo, e^hi);
  * R^2 in the transformed coordinates;
  * the relative error |prediction - measurement| / measurement at every measured size (mean and
    maximum), and a hold-out check: the fit of all sizes but the largest predicts the largest.
A growth claim needs at least 5 sizes (Fit.enough); with fewer, the fit is still computed but
marked as not enough. A fit needs y > 0 (and x > 0 for the power model).
"""
import math
from dataclasses import dataclass, field

MIN_SIZES = 5   # Section 7.3: a growth claim rests on at least 5 sizes

# Two-sided 95 % critical values of Student's t, t(0.975, df). For df beyond the table the next
# smaller tabulated df is used (slightly wider, so the interval stays conservative).
T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262,
       10: 2.228, 11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110,
       18: 2.101, 19: 2.093, 20: 2.086, 21: 2.080, 22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060,
       26: 2.056, 27: 2.052, 28: 2.048, 29: 2.045, 30: 2.042, 40: 2.021, 60: 2.000, 120: 1.980}


def t95(df):
    if df < 1:
        raise ValueError("need at least 3 points for a confidence interval")
    if df in T95:
        return T95[df]
    return T95[max(k for k in T95 if k <= df)]


class FitError(ValueError):
    pass


@dataclass
class Fit:
    model: str                 # "power" or "exponential"
    n: int                     # number of sizes
    a: float                   # intercept in log coordinates
    b: float                   # slope in log coordinates
    b_ci: tuple                # 95 % CI of b (None, None) if n < 3
    r2: float
    xs: tuple = ()
    ys: tuple = ()
    rel_errors: tuple = ()     # |pred - y| / y at every size
    holdout: dict = field(default_factory=dict)   # {"x", "measured", "predicted", "rel_error"}

    @property
    def enough(self):
        return self.n >= MIN_SIZES

    @property
    def base(self):
        return math.exp(self.b) if self.model == "exponential" else None

    @property
    def base_ci(self):
        if self.model != "exponential" or self.b_ci[0] is None:
            return (None, None)
        return (math.exp(self.b_ci[0]), math.exp(self.b_ci[1]))

    def predict(self, x):
        if self.model == "power":
            if x <= 0:
                raise FitError("the power model needs x > 0")
            return math.exp(self.a + self.b * math.log(x))
        return math.exp(self.a + self.b * x)

    @property
    def mean_rel_error(self):
        return sum(self.rel_errors) / len(self.rel_errors) if self.rel_errors else None

    @property
    def max_rel_error(self):
        return max(self.rel_errors) if self.rel_errors else None

    def describe(self):
        lo, hi = self.b_ci
        if self.model == "power":
            head = f"slope {self.b:.3f}"
            ci = f"[{lo:.3f}, {hi:.3f}]" if lo is not None else "n/a"
        else:
            blo, bhi = self.base_ci
            head = f"base {self.base:.3f}"
            ci = f"[{blo:.3f}, {bhi:.3f}]" if blo is not None else "n/a"
        s = f"{head}, 95% CI {ci}, R^2 {self.r2:.4f}, n {self.n}"
        if self.rel_errors:
            s += f", rel. error mean {100 * self.mean_rel_error:.1f}% max {100 * self.max_rel_error:.1f}%"
        if self.holdout:
            s += f", hold-out {100 * self.holdout['rel_error']:.1f}%"
        if not self.enough:
            s += f"  (fewer than {MIN_SIZES} sizes: no growth claim)"
        return s


def _line(us, vs):
    """Ordinary least squares v = a + b u. Returns a, b, SSE, Sxx, R^2."""
    n = len(us)
    mu, mv = sum(us) / n, sum(vs) / n
    sxx = sum((u - mu) ** 2 for u in us)
    if sxx == 0:
        raise FitError("all sizes are equal: no slope can be fitted")
    sxy = sum((u - mu) * (v - mv) for u, v in zip(us, vs))
    b = sxy / sxx
    a = mv - b * mu
    sse = sum((v - (a + b * u)) ** 2 for u, v in zip(us, vs))
    sst = sum((v - mv) ** 2 for v in vs)
    r2 = 1.0 if sst == 0 else 1.0 - sse / sst
    return a, b, sse, sxx, r2


def _fit(model, xs, ys, holdout=True):
    xs, ys = tuple(xs), tuple(ys)
    if len(xs) != len(ys):
        raise FitError("xs and ys differ in length")
    if len(xs) < 2:
        raise FitError("a fit needs at least 2 sizes")
    if any(y <= 0 for y in ys):
        raise FitError("a log fit needs every measurement > 0")
    if model == "power":
        if any(x <= 0 for x in xs):
            raise FitError("the power model needs every size > 0")
        us = [math.log(x) for x in xs]
    elif model == "exponential":
        us = [float(x) for x in xs]
    else:
        raise FitError(f"unknown model {model!r}")
    vs = [math.log(y) for y in ys]
    a, b, sse, sxx, r2 = _line(us, vs)
    n = len(xs)
    if n >= 3:
        se = math.sqrt(sse / (n - 2) / sxx)
        h = t95(n - 2) * se
        ci = (b - h, b + h)
    else:
        ci = (None, None)
    f = Fit(model, n, a, b, ci, r2, xs, ys)
    f.rel_errors = tuple(abs(f.predict(x) - y) / y for x, y in zip(xs, ys))
    if holdout and n >= 3:
        k = max(range(n), key=lambda i: xs[i])
        rest = [i for i in range(n) if i != k]
        g = _fit(model, [xs[i] for i in rest], [ys[i] for i in rest], holdout=False)
        p = g.predict(xs[k])
        f.holdout = {"x": xs[k], "measured": ys[k], "predicted": p, "rel_error": abs(p - ys[k]) / ys[k]}
    return f


def fit_power(xs, ys):
    """Log-log least squares: y = C * x^b (polynomial growth)."""
    return _fit("power", xs, ys)


def fit_exponential(xs, ys):
    """Semi-log least squares: y = C * base^x (exponential growth)."""
    return _fit("exponential", xs, ys)


FITS = {"power": fit_power, "exponential": fit_exponential}


def relative_error(predicted, measured):
    """|predicted - measured| / measured (used for the prediction log and DNF points)."""
    if measured == 0:
        raise FitError("relative error is undefined for a measurement of 0")
    return abs(predicted - measured) / abs(measured)


def predict_next(model, xs, ys, x):
    """Predict y at x from the sizes measured so far (used to skip a run expected to be DNF and to
    report the missing point). Needs at least 2 measured sizes."""
    return FITS[model](xs, ys).predict(x)
