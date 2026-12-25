// Everything built or cast (dress.py hard_material): wood, painted and galvanised steel, concrete, brick, glass, stone. A tileable scan, the mesh's own
// weathering in its vertex colours, rust where the coat has gone, and the rain.
//
// Inputs: Base, Orm (occlusion, roughness, metal; with a rust layer the first is where the coat gives way first), Rust, RustOrm (the layer under a metal's coat), Vertex (rgb over the base colour, a: how much of the coat is
// left), Rusty (0: a is not a coat), Position (cm), Chance (per instance), Noise, Metal and Rough (the share of the maps' own values), Wetness, Up.
// Outputs: base colour; Roughness, Metallic, Occlusion, Bare (how much rust shows, for the normal).
float2 m = Position.xy * 0.01;
float4 broad = Noise.SampleLevel(NoiseSampler, (Position.xy + Position.z * 0.7) * 0.01 / 7.0, 2.0);
// Rust eats a coat from its chips and scratches outwards: a coat's first channel says where it gives way first (0 first, 1 last), so the share lost is the share bare.
float lost = Rusty * (1.0 - Vertex.w);
Bare = Rusty * smoothstep(Orm.r - 0.06, Orm.r + 0.06, lost * (1.0 + 0.5 * (broad.r - 0.5))) * step(0.02, lost);
float3 coat = Base * Vertex.rgb;
float3 rust = Rust * lerp(1.0, saturate(Vertex.rgb * 1.6), 0.35);
float3 colour = lerp(coat, rust, Bare);
// No two of a kind are equally dark, and no wall is equally dirty from end to end.
colour *= (0.90 + 0.20 * Chance) * (0.93 + 0.14 * broad.g);
float3 orm = lerp(Orm, RustOrm, Bare);
Occlusion = lerp(orm.r, 1.0, Rusty);
Roughness = clamp(orm.g * Rough, 0.04, 1.0);
// Metal that has stood outside for years wears a skin of oxide, which scatters as paint does and hardly mirrors; only what is rubbed smooth still does (a rail's head).
// All metal, the loop's steel stood black against the sky wherever the sun was behind it.
float metal = saturate(orm.b * Metal) * (1.0 - Bare);
float skin = smoothstep(0.22, 0.42, Roughness);
Metallic = metal * lerp(1.0, 0.15, skin);
colour *= lerp(1.0, 0.88, metal * skin);
// Rain darkens what drinks it and films what does not; it runs off steep faces.
float wet = Wetness * lerp(0.65, 1.0, saturate(Up.z));
float drinks = saturate((Roughness - 0.35) * 2.2) * (1.0 - Metallic);
colour *= lerp(1.0, 0.62, wet * drinks);
Roughness = lerp(Roughness, 0.22 + 0.25 * Roughness, wet * 0.75);
return colour;
