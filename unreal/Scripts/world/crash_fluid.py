"""Fire, smoke, dust and steam of a crash: real fluid simulations, baked to what the game's sprites need (crash_sheets.py packs them).

Usage: python crash_fluid.py <burst|engine|puff|dirt|steam> <out folder> [scale]     scale: grid cells a side against the full size (0.5 for a quick look)

The gas is solved on a staggered grid on the graphics card (OpenCL, which its driver brings along; nothing to install): MacCormack advection, a pressure solve over solid ground and
under an open top and between open sides; what the gas carries lies on a grid twice as fine, with the turbulence the coarse one cannot hold added to it. Fire is a mixture
fraction with infinitely fast chemistry: fuel burns where it has met just enough air, which is a wrinkled sheet and not a cloud; the soot of its rich side glows as a black body until
it has radiated its heat away and is smoke from then on. Units are SI and the light is in cd/m2, so that the game's exposure decides how bright a flame looks by day and by night.

Every picture is a view along one axis: what the smoke lets through, its own glow (thousands of cd/m2), how much it sends to the eye of light falling in from six sides (the game's sun, sky
and lamps weigh them), and how it moves across the picture (so that slow motion can draw the moments between two pictures).

(Until this ran on the card it was numba on the processor: the same scheme, ten minutes a second of fire while the machine did other work. Blender's own solver was left out: it hands
over no velocities with its light and wants a path tracer for every picture, where the six lights here are sums along the grid's axes.)
"""
import ctypes as ct
import json
import math
import os
import sys
import time

import numpy as np

G = 9.81

KERNELS = r"""
#define AT(i,j,k) ((((i)*NY+(j))*NZ)+(k))
#define AW(i,j,k) ((((i)*NY+(j))*(NZ+1))+(k))
#define AF(i,j,k) ((((size_t)(i)*FY+(j))*FZ)+(k))
#define WRAP(i,n) ((i)<0?(i)+(n):((i)>=(n)?(i)-(n):(i)))

float tri(__global const float* f, int nz, float x, float y, float z)
{
    // The field at a place in its own cells: round and round in x and y, held at the ends in z.
    float fx = floor(x), fy = floor(y), fz = floor(z), a = x - fx, b = y - fy, c = z - fz;
    int i = (int)fx, j = (int)fy, k = (int)fz;
    if (k < 0) { k = 0; c = 0.0f; } else if (k >= nz - 1) { k = nz - 2; c = 1.0f; }
    i = WRAP(i, NX); j = WRAP(j, NY);
    int i1 = i + 1 < NX ? i + 1 : 0, j1 = j + 1 < NY ? j + 1 : 0;
    int p00 = (i * NY + j) * nz + k, p01 = (i * NY + j1) * nz + k, p10 = (i1 * NY + j) * nz + k, p11 = (i1 * NY + j1) * nz + k;
    float p = mix(mix(f[p00], f[p00 + 1], c), mix(f[p01], f[p01 + 1], c), b);
    float q = mix(mix(f[p10], f[p10 + 1], c), mix(f[p11], f[p11 + 1], c), b);
    return mix(p, q, a);
}

float tri_range(__global const float* f, int nz, float x, float y, float z, float* low, float* high)
{
    float fx = floor(x), fy = floor(y), fz = floor(z), a = x - fx, b = y - fy, c = z - fz;
    int i = (int)fx, j = (int)fy, k = (int)fz;
    if (k < 0) { k = 0; c = 0.0f; } else if (k >= nz - 1) { k = nz - 2; c = 1.0f; }
    i = WRAP(i, NX); j = WRAP(j, NY);
    int i1 = i + 1 < NX ? i + 1 : 0, j1 = j + 1 < NY ? j + 1 : 0;
    float8 v = (float8)(f[(i * NY + j) * nz + k], f[(i * NY + j) * nz + k + 1], f[(i * NY + j1) * nz + k], f[(i * NY + j1) * nz + k + 1],
                        f[(i1 * NY + j) * nz + k], f[(i1 * NY + j) * nz + k + 1], f[(i1 * NY + j1) * nz + k], f[(i1 * NY + j1) * nz + k + 1]);
    float4 lo = fmin(v.lo, v.hi), hi = fmax(v.lo, v.hi);
    *low = fmin(fmin(lo.x, lo.y), fmin(lo.z, lo.w));
    *high = fmax(fmax(hi.x, hi.y), fmax(hi.z, hi.w));
    return mix(mix(mix(v.s0, v.s1, c), mix(v.s2, v.s3, c), b), mix(mix(v.s4, v.s5, c), mix(v.s6, v.s7, c), b), a);
}

float3 wind(__global const float* u, __global const float* v, __global const float* w, float3 p)
{
    return (float3)(tri(u, NZ, p.x, p.y - 0.5f, p.z - 0.5f), tri(v, NZ, p.x - 0.5f, p.y, p.z - 0.5f), tri(w, NZ + 1, p.x - 0.5f, p.y - 0.5f, p.z));
}

uint mixed(int x, int y, int z, uint s)
{
    uint h = (uint)x * 374761393u + (uint)y * 668265263u + (uint)z * 2246822519u + s * 3266489917u;
    h = (h ^ (h >> 13)) * 1274126177u;
    h = (h ^ (h >> 16)) * 2654435761u;
    return h ^ (h >> 15);
}
float corner(int x, int y, int z, uint s) { return (float)(mixed(x, y, z, s) >> 8) * (2.0f / 16777215.0f) - 1.0f; }
float noise(float3 p, uint s)
{
    float3 f0 = floor(p), f = p - f0;
    int3 i = convert_int3(f0);
    f = f * f * f * (f * (f * 6.0f - 15.0f) + 10.0f);
    float a = mix(mix(corner(i.x, i.y, i.z, s), corner(i.x + 1, i.y, i.z, s), f.x), mix(corner(i.x, i.y + 1, i.z, s), corner(i.x + 1, i.y + 1, i.z, s), f.x), f.y);
    float b = mix(mix(corner(i.x, i.y, i.z + 1, s), corner(i.x + 1, i.y, i.z + 1, s), f.x), mix(corner(i.x, i.y + 1, i.z + 1, s), corner(i.x + 1, i.y + 1, i.z + 1, s), f.x), f.y);
    return mix(a, b, f.z);
}
// About 0, mean square about 1.
float rough(float3 p, uint s) { return 2.3f * (noise(p, s) + 0.55f * noise(p * 2.03f + 7.1f, s + 1) + 0.3f * noise(p * 4.1f + 3.7f, s + 2) + 0.16f * noise(p * 8.3f + 1.9f, s + 3)); }

// ---- the gas ----

__kernel void carry(__global const float* u, __global const float* v, __global const float* w, __global const float* f, __global float* out, int nz, float ox, float oy, float oz, float step, float way)
{
    int i = get_global_id(0), j = get_global_id(1), k = get_global_id(2);
    float3 p = (float3)(i + ox, j + oy, k + oz);
    float3 a = wind(u, v, w, p);
    a = wind(u, v, w, p - 0.5f * step * a) * step * way;
    out[(i * NY + j) * nz + k] = tri(f, nz, i - a.x, j - a.y, k - a.z);
}

__kernel void sharpen(__global const float* u, __global const float* v, __global const float* w, __global const float* f, __global const float* ahead, __global float* back, int nz, float ox, float oy, float oz, float step)
{
    // MacCormack's correction, held within the cells the value came from. The result takes the place of back.
    int i = get_global_id(0), j = get_global_id(1), k = get_global_id(2), n = (i * NY + j) * nz + k;
    float3 p = (float3)(i + ox, j + oy, k + oz);
    float3 a = wind(u, v, w, p);
    a = wind(u, v, w, p - 0.5f * step * a) * step;
    float low, high;
    tri_range(f, nz, i - a.x, j - a.y, k - a.z, &low, &high);
    back[n] = clamp(ahead[n] + 0.5f * (f[n] - back[n]), low, high);
}

__kernel void whirl(__global const float* u, __global const float* v, __global const float* w, __global float4* curl)
{
    int i = get_global_id(0), j = get_global_id(1), k = get_global_id(2), n = AT(i, j, k);
    if (k == 0 || k == NZ - 1) { curl[n] = (float4)(0.0f); return; }
    int ip = i + 1 < NX ? i + 1 : 0, im = i > 0 ? i - 1 : NX - 1, jp = j + 1 < NY ? j + 1 : 0, jm = j > 0 ? j - 1 : NY - 1;
    float dwdy = 0.25f * (w[AW(i, jp, k)] + w[AW(i, jp, k + 1)] - w[AW(i, jm, k)] - w[AW(i, jm, k + 1)]);
    float dvdz = 0.25f * (v[AT(i, j, k + 1)] + v[AT(i, jp, k + 1)] - v[AT(i, j, k - 1)] - v[AT(i, jp, k - 1)]);
    float dudz = 0.25f * (u[AT(i, j, k + 1)] + u[AT(ip, j, k + 1)] - u[AT(i, j, k - 1)] - u[AT(ip, j, k - 1)]);
    float dwdx = 0.25f * (w[AW(ip, j, k)] + w[AW(ip, j, k + 1)] - w[AW(im, j, k)] - w[AW(im, j, k + 1)]);
    float dvdx = 0.25f * (v[AT(ip, j, k)] + v[AT(ip, jp, k)] - v[AT(im, j, k)] - v[AT(im, jp, k)]);
    float dudy = 0.25f * (u[AT(i, jp, k)] + u[AT(ip, jp, k)] - u[AT(i, jm, k)] - u[AT(ip, jm, k)]);
    float3 o = (float3)(dwdy - dvdz, dudz - dwdx, dvdx - dudy);
    curl[n] = (float4)(o, length(o));
}

// The push at the cells' middles: vorticity confinement and what lifts the gas; in w how much small turbulence the place feeds (its shear, cells a second).
__kernel void pushes(__global const float4* curl, __global const float* lift, __global float4* push, float amount, float dt)
{
    int i = get_global_id(0), j = get_global_id(1), k = get_global_id(2), n = AT(i, j, k);
    float3 f = (float3)(0.0f);
    float whole = curl[n].w;
    if (k > 0 && k < NZ - 1)
    {
        int ip = i + 1 < NX ? i + 1 : 0, im = i > 0 ? i - 1 : NX - 1, jp = j + 1 < NY ? j + 1 : 0, jm = j > 0 ? j - 1 : NY - 1;
        float3 g = (float3)(curl[AT(ip, j, k)].w - curl[AT(im, j, k)].w, curl[AT(i, jp, k)].w - curl[AT(i, jm, k)].w, curl[AT(i, j, k + 1)].w - curl[AT(i, j, k - 1)].w);
        g /= length(g) + 1e-6f;
        f = amount * cross(g, curl[n].xyz);
    }
    f.z += lift[n] * dt;
    push[n] = (float4)(f, whole);
}

__kernel void shove(__global float* u, __global float* v, __global float* w, __global const float4* push)
{
    int i = get_global_id(0), j = get_global_id(1), k = get_global_id(2), n = AT(i, j, k);
    int im = i > 0 ? i - 1 : NX - 1, jm = j > 0 ? j - 1 : NY - 1;
    u[n] += 0.5f * (push[n].x + push[AT(im, j, k)].x);
    v[n] += 0.5f * (push[n].y + push[AT(i, jm, k)].y);
    if (k > 0) w[AW(i, j, k)] += 0.5f * (push[n].z + push[AT(i, j, k - 1)].z);
}

float rim(int i, int n) { float wide = fmax(0.07f * n, 4.0f); return clamp(1.0f - fmin((float)i, (float)(n - 1 - i)) / wide, 0.0f, 1.0f); }

// Open to all sides but the ground. What comes in from outside comes in still, or the edge feeds on its own wind until everything blows apart.
__kernel void calm(__global float* u, __global float* v, __global float* w, float dt)
{
    int i = get_global_id(0), j = get_global_id(1), k = get_global_id(2), n = AT(i, j, k);
    float side = fmax(rim(i, NX), rim(j, NY)), top = clamp(1.0f - (NZ - 1 - k) / fmax(0.07f * NZ, 4.0f), 0.0f, 1.0f), e = fmax(side, top);
    if (e <= 0.0f) return;
    float keep = exp(-dt * 16.0f * e * e);
    u[n] *= keep;
    v[n] *= keep;
    if (w[AW(i, j, k)] < 0.0f || side > top) w[AW(i, j, k)] *= keep;
    if (k == NZ - 1 && w[AW(i, j, NZ)] < 0.0f) w[AW(i, j, NZ)] *= keep;
}

__kernel void diverge(__global const float* u, __global const float* v, __global const float* w, __global const float* source, __global float* rest)
{
    int i = get_global_id(0), j = get_global_id(1), k = get_global_id(2), n = AT(i, j, k);
    int ip = i + 1 < NX ? i + 1 : 0, jp = j + 1 < NY ? j + 1 : 0;
    rest[n] = u[AT(ip, j, k)] - u[n] + v[AT(i, jp, k)] - v[n] + w[AW(i, j, k + 1)] - (k > 0 ? w[AW(i, j, k)] : 0.0f) - source[n];
}

__kernel void relax(__global float* p, __global const float* rest, int colour, float over)
{
    int i = get_global_id(0), j = get_global_id(1), k = 2 * (int)get_global_id(2) + ((i + j + colour) & 1);
    if (k >= NZ || i == 0 || j == 0 || i == NX - 1 || j == NY - 1) return;      // no pressure at the open sides
    int ip = i + 1 < NX ? i + 1 : 0, im = i > 0 ? i - 1 : NX - 1, jp = j + 1 < NY ? j + 1 : 0, jm = j > 0 ? j - 1 : NY - 1, n = AT(i, j, k);
    float s = p[AT(ip, j, k)] + p[AT(im, j, k)] + p[AT(i, jp, k)] + p[AT(i, jm, k)], d = 4.0f;
    if (k > 0) { s += p[n - 1]; d += 1.0f; }
    if (k < NZ - 1) { s += p[n + 1]; d += 1.0f; } else d += 2.0f;
    p[n] += over * ((s - rest[n]) / d - p[n]);
}

__kernel void unpress(__global float* u, __global float* v, __global float* w, __global const float* p)
{
    int i = get_global_id(0), j = get_global_id(1), k = get_global_id(2), n = AT(i, j, k);
    int im = i > 0 ? i - 1 : NX - 1, jm = j > 0 ? j - 1 : NY - 1;
    u[n] -= p[n] - p[AT(im, j, k)];
    v[n] -= p[n] - p[AT(i, jm, k)];
    if (k > 0) w[AW(i, j, k)] -= p[n] - p[n - 1]; else w[AW(i, j, 0)] = 0.0f;
    if (k == NZ - 1) w[AW(i, j, NZ)] += 2.0f * p[n];
}

// ---- what it carries: x the mixture fraction or the cloud's thickness, y the heat it has lost (its share times the fraction) or its warmth, z soot, w the temperature ----

float4 tri4(__global const float4* f, float3 q, float4* low, float4* high)
{
    float3 b = floor(q), t = q - b;
    int i = (int)b.x, j = (int)b.y, k = (int)b.z;
    if (k < 0) { k = 0; t.z = 0.0f; } else if (k >= FZ - 1) { k = FZ - 2; t.z = 1.0f; }
    i = WRAP(i, FX); j = WRAP(j, FY);
    int i1 = i + 1 < FX ? i + 1 : 0, j1 = j + 1 < FY ? j + 1 : 0;
    size_t p00 = AF(i, j, k), p01 = AF(i, j1, k), p10 = AF(i1, j, k), p11 = AF(i1, j1, k);
    float4 a = f[p00], c = f[p00 + 1], d = f[p01], e = f[p01 + 1], g = f[p10], h = f[p10 + 1], m = f[p11], n = f[p11 + 1];
    if (low) { *low = fmin(fmin(fmin(a, c), fmin(d, e)), fmin(fmin(g, h), fmin(m, n))); *high = fmax(fmax(fmax(a, c), fmax(d, e)), fmax(fmax(g, h), fmax(m, n))); }
    return mix(mix(mix(a, c, t.z), mix(d, e, t.z), t.y), mix(mix(g, h, t.z), mix(m, n, t.z), t.y), t.x);
}

float3 stir(__global const float4* eddy, float3 q)
{
    float3 b = floor(q), t = q - b;
    int3 i = convert_int3(b) & (EDDY - 1), j = (i + 1) & (EDDY - 1);
    #define E(a, b, c) eddy[((a) * EDDY + (b)) * EDDY + (c)].xyz
    return mix(mix(mix(E(i.x, i.y, i.z), E(i.x, i.y, j.z), t.z), mix(E(i.x, j.y, i.z), E(i.x, j.y, j.z), t.z), t.y),
               mix(mix(E(j.x, i.y, i.z), E(j.x, i.y, j.z), t.z), mix(E(j.x, j.y, i.z), E(j.x, j.y, j.z), t.z), t.y), t.x);
}

float3 origin(__global const float* u, __global const float* v, __global const float* w, __global const float4* push, __global const float4* eddy, float3 shift, float small, float step, int i, int j, int k, float sign)
{
    // Where the gas of a fine cell came from (sign 1) or goes to (-1), in fine cells.
    float3 x = (float3)(i + 0.5f, j + 0.5f, k + 0.5f), c = x * 0.5f;
    float3 a = wind(u, v, w, c);
    c -= 0.5f * step * sign * a;
    a = wind(u, v, w, c);
    int ci = WRAP((int)floor(c.x), NX), cj = WRAP((int)floor(c.y), NY), ck = clamp((int)floor(c.z), 0, NZ - 1);
    float m = fmin(push[AT(ci, cj, ck)].w * small, 3.0f);
    if (m > 1e-3f) a += m * stir(eddy, x * 0.5f + shift);
    return x - step * 2.0f * sign * a - 0.5f;
}

__kernel void bring(__global const float* u, __global const float* v, __global const float* w, __global const float4* push, __global const float4* eddy, __global const float4* f, __global float4* out, float sx, float sy, float sz, float small, float step, float sign)
{
    int i = get_global_id(0), j = get_global_id(1), k = get_global_id(2);
    out[AF(i, j, k)] = tri4(f, origin(u, v, w, push, eddy, (float3)(sx, sy, sz), small, step, i, j, k, sign), 0, 0);
}

__kernel void bring_sharp(__global const float* u, __global const float* v, __global const float* w, __global const float4* push, __global const float4* eddy, __global const float4* f, __global const float4* ahead, __global float4* back, float sx, float sy, float sz, float small, float step)
{
    int i = get_global_id(0), j = get_global_id(1), k = get_global_id(2);
    size_t n = AF(i, j, k);
    float4 low, high;
    tri4(f, origin(u, v, w, push, eddy, (float3)(sx, sy, sz), small, step, i, j, k, 1.0f), &low, &high);
    back[n] = clamp(ahead[n] + 0.5f * (f[n] - back[n]), low, high);
}

// What the gas has radiated is carried as a share times the mixture fraction: only so it mixes as heat does. The share by itself, thinned with air that has lost nothing, lit every rim up again.
float lost_of(float4 m) { return m.x > 1e-5f ? clamp(m.y / m.x, 0.0f, 0.93f) : 0.0f; }

float heat_of(float f, float lost)
{
    // The flame sheet's temperature, less what the gas has radiated.
    float full = 1850.0f * (f < MIXED ? f / MIXED : fmax(1.0f - (f - MIXED) / (0.62f - MIXED), 0.12f));
    return 300.0f + full * (1.0f - lost);
}

// The temperature the mixture has, and the soot: made where the flame is rich and hot, eaten at its lean side.
__kernel void burn(__global float4* mixt, float dt, float cool, float make, float eat, float keep_z, float keep_soot)
{
    size_t n = AF(get_global_id(0), get_global_id(1), get_global_id(2));
    float4 m = mixt[n];
    float out = fmax(rim(get_global_id(0), FX), rim(get_global_id(1), FY)), in = out > 0.9f ? 0.0f : 1.0f - 0.12f * out;
    float f = m.x * keep_z * in, lost = lost_of(m), soot = m.z * keep_soot * in;
    if (f < 1e-4f && soot < 1e-6f) { mixt[n] = (float4)(f, 0.0f, 0.0f, 300.0f); return; }
    float t = heat_of(f, lost);
    // A sooty gas gives its heat away with the fourth power of its temperature.
    float black = fmin(soot * 1.4f + 0.10f, 1.0f), q = t / 1500.0f;
    q *= q;
    lost = fmin(lost + dt * cool * black * q * q * (1.0f - lost), 0.93f);
    if (t > 1250.0f && f > MIXED)
    {
        float rich = fmin((f - MIXED) / 0.05f, 1.0f) * fmax(1.0f - (f - MIXED) / 0.40f, 0.0f);
        soot += dt * make * rich * fmin((t - 1250.0f) / 350.0f, 1.0f) * (1.0f - soot);
    }
    if (t > 1350.0f && f < MIXED * 1.6f)
        soot -= dt * eat * fmin((t - 1350.0f) / 300.0f, 1.0f) * soot * clamp(1.6f - f / MIXED, 0.0f, 1.0f);
    mixt[n] = (float4)(f, lost * f, soot, t);
}

// A cloud that does not burn: thins out as it mixes with the dry air (dry), settles or fades (keep), cools.
__kernel void fade(__global float4* mixt, float dry, float keep, float cool)
{
    size_t n = AF(get_global_id(0), get_global_id(1), get_global_id(2));
    float4 m = mixt[n];
    float out = fmax(rim(get_global_id(0), FX), rim(get_global_id(1), FY)), in = out > 0.9f ? 0.0f : 1.0f - 0.12f * out;
    mixt[n] = (float4)(fmax(m.x - dry, 0.0f) * keep * in, m.y * cool, 0.0f, 300.0f);
}

__kernel void gather(__global const float4* mixt, __global float4* means)
{
    int i = get_global_id(0), j = get_global_id(1), k = get_global_id(2);
    float4 s = (float4)(0.0f);
    for (int a = 0; a < 2; a++) for (int b = 0; b < 2; b++) for (int c = 0; c < 2; c++) s += mixt[AF(2 * i + a, 2 * j + b, 2 * k + c)];
    means[AT(i, j, k)] = s * 0.125f;
}

// What lifts the gas (m/s2 in cells a second: scaled by the caller) and how much it swells by its own heat (1/s).
__kernel void lifts(__global const float4* means, __global float* before, __global float* lift, __global float* source, float strength, float heavy, float warm, float swell, float dt, float h)
{
    size_t n = AT(get_global_id(0), get_global_id(1), get_global_id(2));
    float4 m = means[n];
    lift[n] = strength * 9.81f * (1.0f - 300.0f / m.w) - m.z * heavy + m.y * warm - m.x * (warm != 0.0f ? heavy : 0.0f);
    source[n] = swell > 0.0f ? clamp((m.w - before[n]) / m.w / dt, 0.0f, 9.0f) * swell * h : 0.0f;
    before[n] = m.w;
}

// ---- where it comes from ----

float3 place(int i, int j, int k, float h, int nx, int ny) { return (float3)((i + 0.5f - 0.5f * nx) * h, (j + 0.5f - 0.5f * ny) * h, (k + 0.5f) * h); }
float seat(float3 p, float3 centre, float3 radii, float grain, float amount, float3 drift, uint seed)
{
    return clamp((1.0f - length((p - centre) / radii) + amount * rough((p + drift) / grain, seed)) * 4.0f, 0.0f, 1.0f);
}

// Fills the fine grid: kind 0 the burst's petrol, 1 the patches of an engine's fire, 2 a cloud's blob.
__kernel void fill(__global float4* mixt, int kind, float h, float4 centre, float4 radii, float4 drift, float amount, float level, float warm, uint seed)
{
    int i = get_global_id(0), j = get_global_id(1), k = get_global_id(2);
    size_t n = AF(i, j, k);
    float3 p = place(i, j, k, h, FX, FY);
    if (kind == 1)
    {
        if (k >= 6) return;
        float x = p.x / radii.x, y = p.y / radii.y;
        float on = exp(-(x * x * x * x + y * y * y * y)) * (rough((p + drift.xyz) / radii.w, seed) + 0.15f > 0.0f ? 1.0f : 0.0f);
        if (on > 0.02f) mixt[n].x = fmax(mixt[n].x, on * level);
        return;
    }
    float s = seat(p, centre.xyz, radii.xyz, radii.w, amount, drift.xyz, seed);
    if (s <= 0.0f) return;
    float full = kind == 0 ? s * (0.86f + 0.10f * rough(p / radii.w * 1.7f, seed + 9)) : s * level;
    mixt[n].x = fmax(mixt[n].x, clamp(full, 0.0f, 1.0f));
    if (kind == 2) mixt[n].y = fmax(mixt[n].y, s * warm);
}

// Sets the gas moving in the same blob: way 0 outward from a point (the burst), 1 outward along the ground and up (dust), 2 straight up (a jet, a waft).
__kernel void blow(__global float* u, __global float* v, __global float* w, int way, float h, float4 centre, float4 radii, float4 drift, float amount, float fast, float spread, float up, float hold, uint seed)
{
    int i = get_global_id(0), j = get_global_id(1), k = get_global_id(2), n = AT(i, j, k);
    float3 p = place(i, j, k, h, NX, NY);
    float s = way == 3 ? (k > 0 && k < 4 ? exp(-(pown(p.x / radii.x, 4) + pown(p.y / radii.y, 4))) * (rough((p + drift.xyz) / radii.w, seed) + 0.15f > 0.0f ? 1.0f : 0.0f) : 0.0f)
                      : seat(p, centre.xyz, radii.xyz, radii.w, amount, drift.xyz, seed);
    if (s <= 0.01f) return;
    float r1 = rough(p / 0.6f + 31.0f, seed + 20), r2 = rough(p / 0.6f + 57.0f, seed + 21), r3 = rough(p / 0.6f + 83.0f, seed + 22);
    float3 want;
    if (way == 0)
    {
        float3 q = (float3)(p.x, p.y, p.z - 0.35f);
        float far = length(q) + 0.15f;
        want = (fast + spread * r1) * (float3)(p.x, p.y, (p.z - 0.20f) * up) / far;
    }
    else if (way == 1)
    {
        float far = length(p.xy) + 0.12f;
        want = (float3)(fmax(fast + spread * r1, 0.5f) * p.xy / far, up + 0.8f * up * r2);
    }
    else want = (float3)(spread * r1, spread * r2, up + (way == 3 ? 0.0f : spread * 1.4f * r3));
    float share = s * hold;
    u[n] += (want.x - u[n]) * share;
    v[n] += (want.y - v[n]) * share;
    w[AW(i, j, k)] += (want.z - w[AW(i, j, k)]) * share;
}

// ---- the pictures ----

// Soot is what glows: a flame that has none yet is a pale blue one that daylight drowns (with eight times as much here every billow stood in an orange veil with an outline).
float darkness(float4 m, float thick, int fire) { return fire ? m.z * thick + (m.w > 1300.0f ? 0.0015f * thick : 0.0f) : clamp(m.x, 0.0f, 1.0f) * thick; }

float3 spline(float t) { return (float3)(0.5f * (0.5f - t) * (0.5f - t), 0.75f - t * t, 0.5f * (0.5f + t) * (0.5f + t)); }      // a smooth curve through three cells, -0.5..0.5 of the middle one

float4 across_ray(__global const float4* mixt, int axis, int d, int a, int k, int across, float3 wa, float3 wk)
{
    float4 s = (float4)(0.0f);
    for (int q = -1; q < 2; q++)
    {
        int row = clamp(k + q, 0, FZ - 1);
        float4 line = (float4)(0.0f);
        for (int p = -1; p < 2; p++)
        {
            int column = clamp(a + p, 0, across - 1);
            line += (p < 0 ? wa.x : p == 0 ? wa.y : wa.z) * mixt[axis == 0 ? AF(d, column, row) : AF(column, d, row)];
        }
        s += (q < 0 ? wk.x : q == 0 ? wk.y : wk.z) * line;
    }
    return s;
}

// What an eye far off sees along x (axis 0) or y (1): covered, glow (rgb, cd/m2), the movement across the picture and up it weighed by what is seen, that weight.
// finer: rays a cell. The flame's sheet is thinner than a cell: with one ray a cell its rims came out as a saw's teeth, which the driver sees from two metres, and with straight lines
// between the cells every billow bore rings like sawn wood.
__kernel void look(__global const float4* mixt, __global const float* u, __global const float* v, __global const float* w, __global const float4* table, __global float8* out, int axis, float thick, int fire, float share, float h, float foot, int finer)
{
    int row_ = get_global_id(0), column = get_global_id(1), across = axis == 0 ? FY : FX, deep = axis == 0 ? FX : FY;
    int a = column / finer, k = row_ / finer;
    float3 wa = spline((column % finer + 0.5f) / finer - 0.5f), wk = spline((row_ % finer + 0.5f) / finer - 0.5f);
    thick *= foot > 0.0f ? smoothstep(0.15f, 1.0f, (row_ + 0.5f) / finer * h / foot) : 1.0f;      // a steady source has a hard lower edge: it is hidden in what burns
    float through = 1.0f, weight = 0.0f, mu = 0.0f, mv = 0.0f;
    float3 glow = (float3)(0.0f);
    float4 last, m = across_ray(mixt, axis, 0, a, k, across, wa, wk), next = m;
    for (int d = 0; d < deep - 1; d++)
    {
        int i = axis == 0 ? d : a, j = axis == 0 ? a : d;
        last = d > 0 ? m : next;
        m = next;
        next = across_ray(mixt, axis, d + 1, a, k, across, wa, wk);
        int parts = fire && fmin(m.x, fmin(last.x, next.x)) < 0.30f && fabs(last.x - next.x) + fabs(m.x - next.x) > 0.006f ? 14 : fire ? 2 : 1;      // looked for in small steps
        float seen = 0.0f, bit = h / parts;
        for (int s = 0; s < parts; s++)
        {
            float3 w3 = spline((s + 0.5f) / parts - 0.5f);
            float4 c = w3.x * last + w3.y * m + w3.z * next;
            c.w = fire ? heat_of(c.x, lost_of(c)) : 300.0f;
            float e = darkness(c, thick, fire);
            if (e < 1e-4f) continue;
            float stop = 1.0f - exp(-e * bit), lost = through * stop;
            if (c.w > 800.0f)
            {
                float row = fmin(c.w - 300.0f, 2199.0f);
                int r = (int)row;
                glow += lost * share * mix(table[r].xyz, table[r + 1].xyz, row - r);
            }
            float q = c.w / 1100.0f;
            seen += lost * (1.0f + q * q * q * q * q * q);
            through *= 1.0f - stop;
        }
        if (seen <= 0.0f) continue;
        int I = i / 2, J = j / 2, K = k / 2;
        float flow = axis == 0 ? 0.5f * (v[AT(I, J, K)] + v[AT(I, (J + 1 < NY ? J + 1 : 0), K)]) : 0.5f * (u[AT(I, J, K)] + u[AT((I + 1 < NX ? I + 1 : 0), J, K)]);
        mu += seen * flow;
        mv += seen * 0.5f * (w[AW(I, J, K)] + w[AW(I, J, K + 1)]);
        weight += seen;
        if (through < 0.002f) break;
    }
    out[(FZ * finer - 1 - row_) * across * finer + column] = (float8)(1.0f - through, glow, weight > 1e-5f ? mu / weight : 0.0f, weight > 1e-5f ? mv / weight : 0.0f, weight, 0.0f);
}

__kernel void dim(__global const float4* mixt, __global float* dark, float thick, int fire, float h)
{
    int i = get_global_id(0), j = get_global_id(1), k = get_global_id(2);
    float s = 0.0f;
    for (int a = 0; a < 2; a++) for (int b = 0; b < 2; b++) for (int c = 0; c < 2; c++) s += darkness(mixt[AF(2 * i + a, 2 * j + b, 2 * k + c)], thick, fire);
    dark[AT(i, j, k)] = s * 0.125f * h;
}

// The thickness between each cell and the grid's edge, along +axis and -axis.
__kernel void shade(__global const float* dark, __global float2* sums, int axis)
{
    int a = get_global_id(0), b = get_global_id(1), n = axis == 0 ? NX : axis == 1 ? NY : NZ;
    #define CELL(q) (axis == 0 ? AT(q, a, b) : axis == 1 ? AT(a, q, b) : AT(a, b, q))
    float s = 0.0f;
    for (int q = 0; q < n; q++) { float d = dark[CELL(q)]; sums[CELL(q)].y = s + 0.5f * d; s += d; }
    float all = s;
    for (int q = 0; q < n; q++) { float d = dark[CELL(q)]; sums[CELL(q)].x = all - sums[CELL(q)].y; }
}

// Light from the six sides, each of irradiance pi, as an eye looking along the axis sees it: right, left, top, bottom, from behind the smoke, from the eye's own side.
// Light scattered more than once goes on as if through a thinner cloud (Wrenninge's octaves).
__kernel void lit(__global const float* dark, __global const float2* sx, __global const float2* sy, __global const float2* sz, __global float8* out, int axis, float albedo, int octaves)
{
    int k = get_global_id(0), a = get_global_id(1), across = axis == 0 ? NY : NX, deep = axis == 0 ? NX : NY;
    float8 sum = (float8)(0.0f);
    for (int d = 0; d < deep; d++)
    {
        int n = axis == 0 ? AT(d, a, k) : AT(a, d, k);
        float e = dark[n];
        if (e < 1e-6f) continue;
        float2 side = axis == 0 ? sy[n] : sx[n], along = axis == 0 ? sx[n] : sy[n];
        float8 way = (float8)(side.x, side.y, sz[n].x, sz[n].y, along.x, along.y, 0.0f, 0.0f);
        float eye = along.y, thin = 1.0f, share = albedo;
        for (int o = 0; o < octaves; o++)
        {
            sum += exp(-eye * thin) * e * thin * share * exp(-way * thin);
            thin *= 0.42f;
            share *= albedo * 0.72f;
        }
    }
    out[(NZ - 1 - k) * across + a] = sum;
}
"""


class Card:
    """The graphics card through OpenCL's own functions."""

    def __init__(self):
        self.cl = cl = ct.WinDLL("OpenCL.dll")
        for name in ("clCreateContext", "clCreateCommandQueue", "clCreateProgramWithSource", "clCreateKernel", "clCreateBuffer"):
            getattr(cl, name).restype = ct.c_void_p
        platform, device, error = ct.c_void_p(), ct.c_void_p(), ct.c_int()
        count = ct.c_uint()
        cl.clGetPlatformIDs(0, None, ct.byref(count))
        platforms = (ct.c_void_p * count.value)()
        cl.clGetPlatformIDs(count.value, platforms, None)
        best = -1
        for p in platforms:
            n = ct.c_uint()
            if cl.clGetDeviceIDs(ct.c_void_p(p), ct.c_ulonglong(4), 0, None, ct.byref(n)) or not n.value:
                continue
            devices = (ct.c_void_p * n.value)()
            cl.clGetDeviceIDs(ct.c_void_p(p), ct.c_ulonglong(4), n.value, devices, None)
            for d in devices:
                memory, one = ct.c_ulonglong(), ct.c_uint()
                cl.clGetDeviceInfo(ct.c_void_p(d), 0x101F, 8, ct.byref(memory), None)
                cl.clGetDeviceInfo(ct.c_void_p(d), 0x1035, 4, ct.byref(one), None)      # an integrated chip shares the processor's memory: the card before it
                rank = memory.value * (0.01 if one.value else 1.0)
                if rank > best:
                    best, device = rank, ct.c_void_p(d)
        name = ct.create_string_buffer(200)
        cl.clGetDeviceInfo(device, 0x102B, 200, name, None)
        self.name, self.device = name.value.decode(), device
        self.context = ct.c_void_p(cl.clCreateContext(None, 1, ct.byref(device), None, None, ct.byref(error)))
        self.queue = ct.c_void_p(cl.clCreateCommandQueue(self.context, device, ct.c_ulonglong(0), ct.byref(error)))
        self.held = []

    def build(self, source, options):
        text, error = ct.c_char_p(source.encode()), ct.c_int()
        program = ct.c_void_p(self.cl.clCreateProgramWithSource(self.context, 1, ct.byref(text), None, ct.byref(error)))
        if self.cl.clBuildProgram(program, 1, ct.byref(self.device), options.encode(), None, None):
            log = ct.create_string_buffer(60000)
            self.cl.clGetProgramBuildInfo(program, self.device, 0x1183, ct.c_size_t(60000), log, None)
            raise RuntimeError(log.value.decode(errors="replace")[:6000])
        self.program, self.kernels = program, {}

    def room(self, floats):
        error = ct.c_int()
        made = ct.c_void_p(self.cl.clCreateBuffer(self.context, ct.c_ulonglong(1), ct.c_size_t(int(floats) * 4), None, ct.byref(error)))
        if error.value:
            raise MemoryError(f"no room for {floats * 4 / 1e6:.0f} MB on {self.name} ({error.value})")
        zero = ct.c_float(0.0)
        self.check(self.cl.clEnqueueFillBuffer(self.queue, made, ct.byref(zero), ct.c_size_t(4), ct.c_size_t(0), ct.c_size_t(int(floats) * 4), 0, None, None), "fill")
        return made

    def put(self, buffer, array):
        array = np.ascontiguousarray(array, np.float32)
        self.check(self.cl.clEnqueueWriteBuffer(self.queue, buffer, 1, ct.c_size_t(0), ct.c_size_t(array.nbytes), array.ctypes.data_as(ct.c_void_p), 0, None, None), "write")

    def get(self, buffer, shape):
        array = np.empty(shape, np.float32)
        self.check(self.cl.clEnqueueReadBuffer(self.queue, buffer, 1, ct.c_size_t(0), ct.c_size_t(array.nbytes), array.ctypes.data_as(ct.c_void_p), 0, None, None), "read")
        return array

    def check(self, code, what):
        if code:
            raise RuntimeError(f"OpenCL error {code} at {what}")

    def run(self, name, size, *arguments):
        """A kernel over a box of cells. Buffers, ints, floats, 4-tuples of floats; numpy uint32 for a seed."""
        if name not in self.kernels:
            error = ct.c_int()
            self.kernels[name] = ct.c_void_p(self.cl.clCreateKernel(self.program, name.encode(), ct.byref(error)))
            self.check(error.value, name)
        kernel = self.kernels[name]
        for n, a in enumerate(arguments):
            a = a if isinstance(a, ct.c_void_p) else ct.c_uint(int(a)) if isinstance(a, np.uint32) else ct.c_int(a) if isinstance(a, int) else (ct.c_float * 4)(*a) if isinstance(a, tuple) else ct.c_float(a)
            self.check(self.cl.clSetKernelArg(kernel, n, ct.c_size_t(ct.sizeof(a)), ct.byref(a)), f"{name}, argument {n}")
        self.check(self.cl.clEnqueueNDRangeKernel(self.queue, kernel, len(size), None, (ct.c_size_t * len(size))(*size), None, 0, None, None), name)

    def wait(self):
        self.check(self.cl.clFinish(self.queue), "finish")


def eddies(n, seed):
    """A block of divergence-free turbulence that repeats, its whirls two to five cells across (what the coarse grid can no longer turn), mean square 1."""
    rng = np.random.default_rng(seed)
    k = np.fft.fftfreq(n)[:, None, None], np.fft.fftfreq(n)[None, :, None], np.fft.rfftfreq(n)[None, None, :]
    size = np.sqrt(k[0] ** 2 + k[1] ** 2 + k[2] ** 2)
    band = np.exp(-((np.log(np.maximum(size, 1e-6)) - math.log(0.30)) / 0.34) ** 2)
    a = [np.fft.rfftn(rng.standard_normal((n, n, n))) * band for _ in range(3)]
    back = lambda q: np.fft.irfftn(1j * q, (n, n, n), axes=(0, 1, 2))
    field = np.stack([back(k[1] * a[2] - k[2] * a[1]), back(k[2] * a[0] - k[0] * a[2]), back(k[0] * a[1] - k[1] * a[0]), np.zeros((n, n, n))], -1)
    return (field / np.sqrt((field ** 2).sum(-1).mean())).astype(np.float32)


def glow_table():
    """A black body's light by its temperature (300 to 2500 K, one row a kelvin): linear sRGB, cd/m2. From Planck's law and the CIE 1931 observer (Wyman's fits)."""
    wave = np.arange(380.0, 781.0, 2.0)
    bell = lambda x, a, m, s, t: a * np.exp(-0.5 * ((x - m) * np.where(x < m, s, t)) ** 2)
    x = bell(wave, 1.056, 599.8, 0.0264, 0.0323) + bell(wave, 0.362, 442.0, 0.0624, 0.0374) + bell(wave, -0.065, 501.1, 0.0490, 0.0382)
    y = bell(wave, 0.821, 568.8, 0.0213, 0.0247) + bell(wave, 0.286, 530.9, 0.0613, 0.0322)
    z = bell(wave, 1.217, 437.0, 0.0845, 0.0278) + bell(wave, 0.681, 459.0, 0.0385, 0.0725)
    kelvin = np.arange(300.0, 2502.0)[:, None]
    metres = wave * 1e-9
    planck = 3.741771852e-16 / math.pi / metres ** 5 / (np.exp(np.minimum(1.438776877e-2 / (metres * kelvin), 600.0)) - 1.0)
    xyz = np.stack([(planck * m).sum(1) * 2e-9 * 683.0 for m in (x, y, z)], 1)
    rgb = np.maximum(xyz @ np.array([[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.2040, 1.0570]]).T, 0.0)
    return np.c_[rgb, np.zeros(len(rgb))].astype(np.float32)


class Gas:
    def __init__(self, size, cells, confine, small, seed):
        """size: metres (x, y, z); cells: along x."""
        self.h = size[0] / cells
        self.n = nx, ny, nz = tuple(int(round(s / self.h / 2)) * 2 for s in size)
        self.confine, self.small = confine, small
        self.fine = tuple(2 * q for q in self.n)
        self.card = card = Card()
        card.build(KERNELS, f"-cl-fast-relaxed-math -cl-mad-enable -DNX={nx} -DNY={ny} -DNZ={nz} -DFX={2 * nx} -DFY={2 * ny} -DFZ={2 * nz} -DEDDY=64 -DMIXED=0.064f")
        cell, more = nx * ny * nz, nx * ny * (nz + 1)
        self.u, self.v, self.w, self.p, self.rest, self.lift, self.source, self.before, self.dark = (card.room(more) for _ in range(9))
        self.a, self.b = card.room(more), card.room(more)
        self.curl, self.push, self.means = (card.room(cell * 4) for _ in range(3))
        self.carried = [card.room(cell * 8 * 4) for _ in range(3)]
        self.sums = [card.room(cell * 2) for _ in range(3)]
        self.eddy, self.table = card.room(64 ** 3 * 4), card.room(2202 * 4)
        card.put(self.eddy, eddies(64, seed))
        card.put(self.table, glow_table())
        self.pictures = None, card.room(max(nx, ny) * nz * 8)
        self.rng = np.random.default_rng(seed + 7)
        self.shift = self.rng.random(3) * 64
        print(f"{card.name}: {nx} x {ny} x {nz} cells of {self.h * 100:.1f} cm, twice as fine for what the gas carries", flush=True)

    @property
    def mixt(self):
        return self.carried[0]

    def step(self, dt, sweeps=46):
        card, n, nx, ny, nz = self.card, self.n, *self.n
        s = dt / self.h
        # What it carries, along one path for all of it; the small eddies come and go within a tenth of a second.
        self.shift = (self.shift + self.rng.normal(0.0, 1.0, 3) * math.sqrt(dt / 0.1) * 1.5) % 64.0
        f, ahead, back = self.carried
        way = (self.u, self.v, self.w, self.push, self.eddy)
        tail = (*(float(q) for q in self.shift), self.small, s)
        card.run("bring", self.fine, *way, f, ahead, *tail, 1.0)
        card.run("bring", self.fine, *way, ahead, back, *tail, -1.0)
        card.run("bring_sharp", self.fine, *way, f, ahead, back, *tail)
        self.carried = [back, f, ahead]
        # The gas itself.
        made = []
        for which, o in enumerate(((0.0, 0.5, 0.5), (0.5, 0.0, 0.5), (0.5, 0.5, 0.0))):
            field, tall = (self.u, self.v, self.w)[which], nz + (which == 2)
            out = card.room(nx * ny * (nz + 1)) if not hasattr(self, "third") else self.third[which]
            made.append(out)
            card.run("carry", (nx, ny, tall), self.u, self.v, self.w, field, self.a, tall, *o, s, 1.0)
            card.run("carry", (nx, ny, tall), self.u, self.v, self.w, self.a, out, tall, *o, s, -1.0)
            card.run("sharpen", (nx, ny, tall), self.u, self.v, self.w, field, self.a, out, tall, *o, s)
        self.third = [self.u, self.v, self.w]
        self.u, self.v, self.w = made
        card.run("whirl", n, self.u, self.v, self.w, self.curl)
        card.run("pushes", n, self.curl, self.lift, self.push, self.confine * dt, dt)
        card.run("shove", n, self.u, self.v, self.w, self.push)
        card.run("calm", n, self.u, self.v, self.w, dt)
        card.run("diverge", n, self.u, self.v, self.w, self.source, self.rest)
        for sweep in range(sweeps):
            over = 1.0 if sweep == 0 else 1.93
            for colour in (0, 1):
                card.run("relax", (nx, ny, nz // 2), self.p, self.rest, colour, over)
        card.run("unpress", n, self.u, self.v, self.w, self.p)
        card.wait()

    def snap(self, thick, fire, albedo, octaves, foot=0.0):
        """This moment as an eye far off sees it along y: what is seen, the light it throws back."""
        card, (nx, ny, nz), (fx, fy, fz) = self.card, self.n, self.fine
        finer = 2 if fire else 1
        if self.pictures[0] is None:
            self.pictures = card.room(max(fx, fy) * fz * finer * finer * 8), self.pictures[1]
        card.run("dim", self.n, self.mixt, self.dark, thick, int(fire), self.h)
        for axis, size in enumerate(((ny, nz), (nx, nz), (nx, ny))):
            card.run("shade", size, self.dark, self.sums[axis], axis)
        axis, across = 1, 0
        card.run("look", (fz * finer, self.fine[across] * finer), self.mixt, self.u, self.v, self.w, self.table, self.pictures[0], axis, thick, int(fire), 0.85, self.h / 2, foot, finer)
        card.run("lit", (nz, self.n[across]), self.dark, *self.sums, self.pictures[1], axis, albedo, octaves)
        seen = card.get(self.pictures[0], (fz * finer, self.fine[across] * finer, 8))[..., :7]
        seen[..., 1:4] *= 1e-3      # a short float ends at 65,504
        light = card.get(self.pictures[1], (nz, self.n[across], 8))[..., :6]
        return seen.astype(np.float16), light.astype(np.float16)


# Metres, cells along x at full size, pictures, pictures a second, confinement (how fast it lets the smallest whirls grow, 1/s: much more and they run away), the small eddies' speed as
# a share of the shear that feeds them, seed, seconds before the first picture.
SCENES = {
    "burst": ((8.0, 8.0, 8.0), 184, 64, 30.0, 0.9, 0.80, 11, 0.0),
    "engine": ((2.6, 2.6, 5.2), 128, 96, 30.0, 0.6, 0.60, 23, 2.4),
    "puff": ((3.0, 3.0, 3.6), 128, 64, 24.0, 0.8, 0.28, 31, 0.0),
    "dirt": ((7.2, 7.2, 3.6), 184, 64, 30.0, 0.8, 0.28, 41, 0.0),
    "steam": ((2.2, 2.2, 3.4), 112, 64, 30.0, 0.8, 0.28, 51, 1.2),
}

BURNS = {"burst": (1.2, 16.0), "engine": (0.8, 21.0)}      # how fast the sooty gas radiates its heat away and how fast the flame's rich side makes soot, 1/s


def scene(name, out, scale):
    """burst: half a litre of petrol, thrown up as spray from the torn engine bay, goes off at once and is a ball of smoke two seconds later. engine: the same car burning on.
    puff: a waft of smoke let go at walking pace, tearing itself up. dirt: soil and road dust thrown out low by the blow. steam: a jet out of a burst radiator, which is gone as
    it mixes with the dry air."""
    size, cells, pictures, rate, confine, small, seed, lead = SCENES[name]
    gas = Gas(size, int(cells * scale / 2) * 2, confine, small, seed)
    card, h = gas.card, gas.h
    fire = name in ("burst", "engine")
    dt = 1.0 / (90.0 if fire else 120.0)
    every, steps = int(round(1.0 / rate / dt)), int(round((lead + pictures / rate) / dt))
    thick = {"burst": 26.0, "engine": 30.0, "puff": 7.0, "dirt": 5.5, "steam": 9.0}[name]     # extinction of the thickest, 1/m: soot takes light away with some 8 m2 a gram
    s = np.uint32(seed)
    frames, t0 = [], time.time()
    if fire:
        card.run("burn", gas.fine, gas.mixt, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0)      # still air at 300 K
        card.run("gather", gas.n, gas.mixt, gas.means)
        card.run("lifts", gas.n, gas.means, gas.before, gas.lift, gas.source, 0.0, 0.0, 0.0, 0.0, dt, h)
    # No air stands still: without its own slow whirls everything here would rise as if turned on a lathe.
    card.run("blow", gas.n, gas.u, gas.v, gas.w, 2, h, (0.0, 0.0, 0.0, 0.0), (1e4, 1e4, 1e4, 1.0), (0.0, 0.0, 0.0, 0.0), 0.0, 0.0, 0.45, 0.0, 1.0, np.uint32(seed + 50))
    for n in range(steps):
        t = n * dt
        if name == "burst" and t < 0.10:
            where = ((0.0, 0.0, 0.55, 0.0), (0.64, 0.46, 0.38, 0.42), (0.0, 0.0, 0.0, 0.0))
            card.run("fill", gas.fine, gas.mixt, 0, h / 2, *where, 0.26, 1.0, 0.0, s)
            card.run("blow", gas.n, gas.u, gas.v, gas.w, 0, h, *where, 0.26, 7.5, 4.2, 1.15, min(dt / 0.02, 1.0), s)
        elif name == "engine":
            # Petrol and plastics burning along the gap round a crumpled bonnet: patches that wander, fed at a walking pace.
            where = ((0.0, 0.0, 0.0, 0.0), (0.52, 0.30, 1.0, 0.21), (t * 0.42, t * 0.16, t * 0.75, 0.0))
            card.run("fill", gas.fine, gas.mixt, 1, h / 2, *where, 0.0, 0.27, 0.0, s)
            card.run("blow", gas.n, gas.u, gas.v, gas.w, 3, h, *where, 0.0, 0.0, 0.0, 0.45, 0.3, s)
        elif name == "puff" and t < 0.20:
            where = ((0.0, 0.0, 0.55, 0.0), (0.34, 0.34, 0.30, 0.26), (0.0, 0.0, 0.0, 0.0))
            card.run("fill", gas.fine, gas.mixt, 2, h / 2, *where, 0.30, 1.0, 1.0, s)
            card.run("blow", gas.n, gas.u, gas.v, gas.w, 2, h, *where, 0.30, 0.0, 0.8, 1.5, 0.3, s)
        elif name == "dirt" and t < 0.16:
            # A ring of dust along the ground, thrown out from under the car and up along what it hit.
            where = ((0.0, 0.0, 0.10, 0.0), (0.95, 0.75, 0.34, 0.30), (0.0, 0.0, 0.0, 0.0))
            card.run("fill", gas.fine, gas.mixt, 2, h / 2, *where, 0.36, max(1.0 - 3.0 * max(t - 0.06, 0.0), 0.0), 0.0, s)
            card.run("blow", gas.n, gas.u, gas.v, gas.w, 1, h, *where, 0.36, 5.4, 4.2, 2.8, 0.5, s)
        elif name == "steam":
            pulse = 0.85 + 0.15 * math.sin(t * 9.0) + 0.1 * math.sin(t * 23.0)
            where = ((0.05 * math.sin(t * 5.0), 0.04 * math.cos(t * 7.0), 0.05, 0.0), (0.17, 0.09, 0.09, 0.10), (0.0, 0.0, -t * 3.0, 0.0))
            card.run("fill", gas.fine, gas.mixt, 2, h / 2, *where, 0.35, min(pulse, 1.0), 1.0, s)
            card.run("blow", gas.n, gas.u, gas.v, gas.w, 2, h, *where, 0.35, 0.0, 1.0, 4.4 * pulse, 0.5, s)
        if fire:
            burst = name == "burst"
            card.run("burn", gas.fine, gas.mixt, dt, *BURNS[name], 14.0, math.exp(-dt * 0.05), math.exp(-dt * (0.10 if burst else 0.05)))
            card.run("gather", gas.n, gas.mixt, gas.means)
            # What burns swells: the ball grows by its own heat.
            card.run("lifts", gas.n, gas.means, gas.before, gas.lift, gas.source, 1.3 if burst else 1.5, 0.25, 0.0, 0.75 if burst and t < 0.6 else 0.0, dt, h)
        else:
            # A drop is gone once the air round it can take its water: the thin edges go first. Dust settles.
            card.run("fade", gas.fine, gas.mixt, dt * 0.10 if name == "steam" else 0.0, math.exp(-dt * 0.8) if name == "dirt" else 1.0, math.exp(-dt * 0.9))
            card.run("gather", gas.n, gas.mixt, gas.means)
            card.run("lifts", gas.n, gas.means, gas.before, gas.lift, gas.source, 0.0, 1.1 if name == "dirt" else 0.0, {"puff": 2.6, "dirt": 1e-6, "steam": 3.6}[name], 0.0, dt, h)
        gas.step(dt)
        if t + dt >= lead - 1e-6 and (n + 1) % every == 0 and len(frames) < pictures:
            if fire:
                card.run("burn", gas.fine, gas.mixt, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0)
            frames.append(gas.snap(thick, fire, 0.32 if fire else 0.97, 2 if fire else 5, {"engine": 0.28, "steam": 0.12}.get(name, 0.0)))
            if len(frames) % 16 == 0:
                w = card.get(gas.w, (gas.n[0], gas.n[1], gas.n[2] + 1))
                print(f"{name}: picture {len(frames)} of {pictures}, {time.time() - t0:.0f} s, rises at {w.max():.1f} m/s, falls at {-w.min():.1f}, brightest {max(float(f[0][..., 1].max()) for f in frames[-16:]):.0f} thousand cd/m2", flush=True)
    os.makedirs(out, exist_ok=True)
    np.savez(os.path.join(out, f"{name}_0.npz"), seen=np.stack([f[0] for f in frames]), light=np.stack([f[1] for f in frames]))
    json.dump({"rate": rate, "cell": h / 2, "size": [q * h for q in gas.n], "pictures": len(frames)}, open(os.path.join(out, f"{name}.json"), "w"))
    print(f"{name}: {len(frames)} pictures in {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    what, folder = sys.argv[1:3]
    scene(what, folder, float(sys.argv[3]) if len(sys.argv) > 3 else 1.0)
