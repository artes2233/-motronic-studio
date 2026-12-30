/* Valve timing of the M50: one cylinder over the whole cycle, with the waves in its intake and exhaust pipe (one-dimensional Euler equations, finite volumes, HLL),
   valves as orifices, burnt gas followed as a share of the mass everywhere. The plenum and the collector are vessels of constant pressure.
   Usage: valves rpm p_plenum_bar intake_centre exhaust_centre intake_duration intake_lift exhaust_duration exhaust_lift [key=value ...]
   Centres in degrees of the crankshaft from the top between the exhaust and the intake stroke; durations as BMW gives them, with their long ramps. */
#include <bits/stdc++.h>
using namespace std; typedef double D; const D PI=acos(-1.0), R=287.0;
struct Set { D bore=.084, stroke=.075, rod=.135, cr=10.0, inV=.033, exV=.0305, inL=.40, inA=.055*.025, exL=.50, exA=PI/4*.038*.038, inC=.62, exC=.66, T0=313, Tport=330, kport=1.0, pex=1.03, rise=.16, ramp=18, fmep0=.75, burn=1.0, spark=0; } S;
struct Gas { D r, u, p, y; };                       // density, speed, pressure, burnt share
inline D cvT(D T, D y) { return 717.0 + 0.12 * (T - 300.0) + 60.0 * y; } // J/kgK, mean from 0
inline D gam(D T, D y) { D cv = 717.0 + 0.18 * (T - 300.0) + 60.0 * y; return 1.0 + R / cv; }
struct Pipe { int n; D dx, A, f, wall, hk; vector<array<D,4>> q; vector<Gas> w;
    void set(int n_, D L, D A_, Gas g, D f_, D wall_, D hk_) { n = n_; dx = L / n; A = A_; f = f_; wall = wall_; hk = hk_; w.assign(n, g); q.resize(n); for (int i = 0; i < n; ++i) q[i] = con(w[i]); }
    static array<D,4> con(Gas g) { const D G = 1.36; return {g.r, g.r * g.u, g.p / (G - 1) + .5 * g.r * g.u * g.u, g.r * g.y}; }
    static Gas prim(const array<D,4>& q) { const D G = 1.36; Gas g; g.r = max(1e-3, q[0]); g.u = q[1] / g.r; g.p = max(500.0, (G - 1) * (q[2] - .5 * g.r * g.u * g.u)); g.y = min(1.0, max(0.0, q[3] / g.r)); return g; }
    static array<D,4> hll(const Gas& a, const Gas& b) { const D G = 1.36; D ca = sqrt(G * a.p / a.r), cb = sqrt(G * b.p / b.r), sl = min(a.u - ca, b.u - cb), sr = max(a.u + ca, b.u + cb); auto qa = con(a), qb = con(b);
        array<D,4> fa{a.r * a.u, a.r * a.u * a.u + a.p, a.u * (qa[2] + a.p), a.r * a.u * a.y}, fb{b.r * b.u, b.r * b.u * b.u + b.p, b.u * (qb[2] + b.p), b.r * b.u * b.y}, o;
        if (sl >= 0) return fa; if (sr <= 0) return fb; for (int k = 0; k < 4; ++k) o[k] = (sr * fa[k] - sl * fb[k] + sl * sr * (qb[k] - qa[k])) / (sr - sl);
        D m = o[0]; o[3] = m > 0 ? m * a.y : m * b.y; return o; }
    void step(D dt, array<D,4> left, array<D,4> right) { vector<array<D,4>> F(n + 1); F[0] = left; F[n] = right;
        auto lim = [](D a, D b) { return a * b <= 0 ? 0.0 : fabs(a) < fabs(b) ? a : b; }; vector<Gas> s(n, Gas{0,0,0,0});
        for (int i = 1; i < n - 1; ++i) s[i] = {lim(w[i].r - w[i-1].r, w[i+1].r - w[i].r), lim(w[i].u - w[i-1].u, w[i+1].u - w[i].u), lim(w[i].p - w[i-1].p, w[i+1].p - w[i].p), lim(w[i].y - w[i-1].y, w[i+1].y - w[i].y)};
        for (int i = 1; i < n; ++i) { Gas a{w[i-1].r + .5 * s[i-1].r, w[i-1].u + .5 * s[i-1].u, w[i-1].p + .5 * s[i-1].p, w[i-1].y + .5 * s[i-1].y}, b{w[i].r - .5 * s[i].r, w[i].u - .5 * s[i].u, w[i].p - .5 * s[i].p, w[i].y - .5 * s[i].y}; F[i] = hll(a, b); }
        D dh = sqrt(4 * A / PI); for (int i = 0; i < n; ++i) { for (int k = 0; k < 4; ++k) q[i][k] += dt / dx * (F[i][k] - F[i+1][k]);
            D T = w[i].p / (R * w[i].r), re = w[i].r * fabs(w[i].u) * dh / 2.2e-5; q[i][1] -= dt * f / (2 * dh) * w[i].r * w[i].u * fabs(w[i].u); q[i][2] += dt * hk * 4 / dh * .026 / dh * .023 * pow(re + 1, .8) * 2.0 * (wall - T); w[i] = prim(q[i]); } }
    D cfl() { D m = 1; for (auto& g : w) m = max(m, fabs(g.u) + sqrt(1.36 * g.p / g.r)); return dx / m; } };
/// Flow through an opening: from (p1,T1,y1) to p2, per effective area; positive from 1 to 2.
D orifice(D p1, D T1, D p2) { const D g = 1.36; D pr = max(p2 / p1, pow(2 / (g + 1), g / (g - 1))); return p1 / sqrt(R * T1) * sqrt(max(0.0, 2 * g / (g - 1) * (pow(pr, 2 / g) - pow(pr, (g + 1) / g)))); }
D lift(D th, D centre, D dur, D top) { D x = (th - centre) / (dur / 2); while (x > 720 / dur) x -= 1440 / dur; while (x < -720 / dur) x += 1440 / dur; if (fabs(x) >= 1) return 0; D c = cos(PI / 2 * x); return top * pow(c, 1.0 + S.ramp / 18.0 * .75); } // soft ramps: BMW's 228 are about 191 at 1 mm
D area(D l, D d, D c) { D throat = PI / 4 * (d * d * .74 - 36e-6); return 2 * c * min(PI * d * l * .92, throat); }
struct Out { D ve, resid, imep, pump, air, bmep; D pmin; };
Out run(D rpm, D ppl, D ic, D ec, D id, D il, D ed, D el) {
    D Ap = PI / 4 * S.bore * S.bore, Vd = Ap * S.stroke, Vc = Vd / (S.cr - 1), rk = S.stroke / 2, w = 6 * rpm; // deg/s
    auto vol = [&](D th) { D t = th * PI / 180; return Vc + Ap * (rk * (1 - cos(t)) + S.rod - sqrt(S.rod * S.rod - rk * rk * sin(t) * sin(t))); };
    Pipe in, ex; D pa = ppl * 1e5, load = min(1.0, ppl), pe = (S.pex + S.rise * pow(rpm / 6000, 2) * load * load) * 1e5; in.set(34, S.inL, S.inA, {pa / (R * S.T0), 0, pa, 0}, .025, S.Tport, S.kport * 1.5); ex.set(40, S.exL, S.exA, {pe / (R * 950), 0, pe, 1}, .03, 700, 1.5);
    D th = -360 + 0, V = vol(th), p = pe, T = 1000, m = p * V / (R * T), y = 1; Out o{}; // th 0 = top between exhaust and intake; -360 = firing top
    for (int cyc = 0; cyc < 14; ++cyc) {
        D W = 0, Wp = 0, xb = 0, Q = 0, pivc = p, Tivc = T, Vivc = V; th = -360; // begins at the firing top of the previous charge: burning is timed around it
        D m0 = m * (1 - y); Q = m0 / 15.7 * 43.0e6 * .93 * (S.burn); // stoichiometric or a little rich: the heat follows the air
        D dur = 45 + 14 * (1 - load) + 8 * (rpm / 6000), sa = -(14 + 10 * min(1.0, rpm / 4000) + 14 * (1 - load)) + S.spark; pivc = p; Tivc = T;
        D yy = y, wall = 430;
        for (D end = 360; th < end - 1e-9;) {
            D dt = min({.5 * in.cfl(), .5 * ex.cfl(), 0.25 / w}); D dth = dt * w; if (th + dth > end) { dth = end - th; dt = dth / w; }
            D li = lift(th, ic, id, il), le = lift(th, -ec, ed, el), Ai = area(li, S.inV, S.inC), Ae = area(le, S.exV, S.exC); if (li <= 0) Ai = 0; if (le <= 0) Ae = 0;
            Gas gi = in.w[in.n-1], ge = ex.w[0]; D Ti = gi.p / (R * gi.r), Te = ge.p / (R * ge.r); D dm = 0, dH = 0, dY = 0; const D cp = 1.36 * R / .36;
            array<D,4> Fi{0, gi.p, 0, 0}, Fe{0, ge.p, 0, 0};
            if (Ai > 0) { D pt = gi.p + (gi.u > 0 ? .5 * gi.r * gi.u * gi.u : 0), q = pt > p ? orifice(pt, Ti, p) * Ai : -orifice(p, T, gi.p) * Ai; D h = q > 0 ? cp * Ti + .5 * gi.u * gi.u : cp * T, yq = q > 0 ? gi.y : y; dm += q; dH += q * h; dY += q * yq; Fi = {q / S.inA, gi.p + q / S.inA * gi.u, q * h / S.inA, q * yq / S.inA}; }
            if (Ae > 0) { D pt = ge.p + (ge.u < 0 ? .5 * ge.r * ge.u * ge.u : 0), q = p > pt ? orifice(p, T, ge.p) * Ae : -orifice(pt, Te, p) * Ae; D h = q > 0 ? cp * T : cp * Te, yq = q > 0 ? y : ge.y; dm -= q; dH -= q * h; dY -= q * yq; Fe = {q / S.exA, ge.p + q / S.exA * ge.u, q * h / S.exA, q * yq / S.exA}; }
            // plenum: a bell mouth; collector: an open end
            Gas g0 = in.w[0], gh; if (g0.u >= 0) { D u = min(g0.u, 300.0), Th = S.T0 - .5 * u * u / 1005, ph = pa * pow(Th / S.T0, 3.5); gh = {ph / (R * Th), u, ph, 0}; } else gh = {g0.r * pow(pa / g0.p, .735), g0.u, pa, g0.y};
            Gas gn = ex.w[ex.n-1], gx = gn; gx.p = pe; if (gn.u >= 0) gx.r = gn.r * pow(pe / gn.p, .735); else gx = {pe / (R * 900), gn.u, pe, 1};
            // the cylinder
            D V2 = vol(th + dth), dV = V2 - V, g = gam(T, y), qb = 0; if (th < -360 + dur + 40) { D z = (th + 360 - (sa + 20)) / dur, z2 = z + dth / dur; auto wb = [](D z) { return z <= 0 ? 0.0 : 1 - exp(-5 * pow(z, 3)); }; D a = wb(z), b = wb(z2); qb = Q * (b - a); xb += b - a; if (th == -360) { qb += Q * a; xb += a; } }
            D sp = 2 * S.stroke * rpm / 60, hc = 3.26 * pow(S.bore, -.2) * pow(p / 1000, .8) * pow(T, -.55) * pow(2.28 * sp + (th < -270 ? 3.24e-3 * Vd * Tivc / max(1.0, pivc * Vivc) * max(0.0, p - pivc) : 0) + 1, .8), Aw = 2.3 * Ap + PI * S.bore * V / Ap;
            D ht = -hc * Aw * (T - wall) * dt; D pn = p + ((g - 1) * (qb + ht + dH * dt * (g / (g - 1) * R) / cp) - g * p * dV) / V; pn = p + ((g - 1) * (qb + ht + dH * dt * (g / (g - 1) * R) / cp) - g * .5 * (p + pn) * dV) / (.5 * (V + V2));
            D dw = .5 * (p + pn) * dV; W += dw; if (th > -180 && th < 180) Wp += dw;
            y = (m * y + dY * dt) / max(1e-7, m + dm * dt); if (qb > 0) y = 1 - (1 - yy) * max(0.0, 1 - xb); m = max(1e-7, m + dm * dt); y = min(1.0, max(0.0, y)); V = V2; p = max(2000.0, pn); T = p * V / (m * R);
            in.step(dt, Pipe::hll(gh, g0), Fi); ex.step(dt, Fe, Pipe::hll(gn, gx)); th += dth;
            if (li > 0 && lift(th, ic, id, il) <= 0) { pivc = p; Tivc = T; Vivc = V; }
        }
        o.air = m * (1 - y) * .985; o.resid = y; o.ve = o.air / (Vd * 1.0e5 * 1.013 / (R * 293)); o.imep = W / Vd / 1e5; o.pump = Wp / Vd / 1e5;
    }
    o.bmep = o.imep - (S.fmep0 + .10 * rpm / 1000 + .020 * pow(rpm / 1000, 2)); return o;
}
int main(int c, char** v) {
    vector<D> a; for (int i = 1; i < c; ++i) { string s = v[i]; auto e = s.find('='); if (e == string::npos) { a.push_back(atof(v[i])); continue; } string k = s.substr(0, e); D x = atof(s.c_str() + e + 1);
        map<string, D*> K{{"inL",&S.inL},{"inA",&S.inA},{"exL",&S.exL},{"exA",&S.exA},{"inC",&S.inC},{"exC",&S.exC},{"T0",&S.T0},{"Tport",&S.Tport},{"kport",&S.kport},{"pex",&S.pex},{"rise",&S.rise},{"ramp",&S.ramp},{"cr",&S.cr},{"spark",&S.spark},{"fmep0",&S.fmep0},{"bore",&S.bore},{"stroke",&S.stroke}}; if (!K.count(k)) return 2; *K[k] = x; }
    Out o = run(a[0], a[1], a[2], a[3], a[4], a[5] / 1000, a[6], a[7] / 1000); printf("%.0f %.3f ve %.4f resid %.4f imep %.3f pump %.3f nm %.1f kgh %.2f\n", a[0], a[1], o.ve, o.resid, o.imep, o.pump, o.bmep * 1e5 * 6 * PI / 4 * S.bore * S.bore * S.stroke / (4 * PI), o.air * a[0] * 3 * 60);
}
