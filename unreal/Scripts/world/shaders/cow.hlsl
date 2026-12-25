// A cow's vertices (built.py cow_material): the mesh stands as the grazing cow; Lift (0..1) raises her head by the way baked beside each point (rural_cow.py),
// Gait swings the legs as she trots, the tail swishes by itself. All in the cow's own frame, centimetres, the nose along +x; returns the offset there.
float3 way = float3(A.x, B.x, A.y) * 100.0;                 // glTF's (dx, dy up, dz south) as Unreal's (x, y south, z up)
float lift = saturate(Lift + (1.0 - Lift) * 0.045 * (sin(Seconds * 0.9 + Phase * 40.0) + sin(Seconds * 2.3 + Phase * 17.0)));   // she crops the grass
float3 p = Local + way * lift;
float3 moved = p;

// Legs: each about a point at the shoulder or the hip, diagonal pairs together, as in a trot.
float front = smoothstep(18.0, 26.0, Local.x) * (1.0 - smoothstep(50.0, 56.0, Local.x));
float hind = 1.0 - smoothstep(-72.0, -62.0, Local.x);
float leg = max(front, hind) * (1.0 - smoothstep(38.0, 66.0, Local.z)) * step(-112.0, Local.x);
float side = Local.y > 0.0 ? 1.0 : -1.0;
float swing = Gait * 0.42 * sin(Stride + (side * (front > hind ? 1.0 : -1.0) > 0.0 ? 0.0 : 3.14159));
float2 hinge = float2(front > hind ? 38.0 : -88.0, 78.0);
float s, c;
sincos(swing * leg, s, c);
float2 arm = Local.xz - hinge;
moved.xz = lerp(moved.xz, hinge + float2(arm.x * c - arm.y * s, arm.x * s + arm.y * c), leg);
moved.z += Gait * 2.5 * abs(sin(Stride)) * (1.0 - leg);

// The tail: what stands out behind the rump.
float tail = smoothstep(-104.0, -118.0, Local.x) * smoothstep(20.0, 40.0, Local.z);
float swish = tail * (0.30 * sin(Seconds * 1.7 + Phase * 23.0) * smoothstep(0.1, 0.9, sin(Seconds * 0.31 + Phase * 9.0) * 0.5 + 0.5) + 0.06 * sin(Seconds * 1.1 + Phase * 5.0));
moved.y += (118.0 - Local.z) * swish * 0.8;
return moved - Local;
