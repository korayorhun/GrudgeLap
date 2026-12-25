// The coat's normal map on the pose between the grazing cow (the mesh's own normals) and the one with her head up (High): what turns the first normal into
// the second turns the map's normal too. Tangent space in, tangent space out.
float3 low = normalize(Parameters.TangentToWorld[2]);
float3 high = normalize(mul(float3(B.y, C.y, C.x), (float3x3)LWCToFloat(GetInstanceToWorld(Parameters))));
float3 now = normalize(lerp(low, high, saturate(Lift)));
float3 v = mul(Bump, Parameters.TangentToWorld);
float3 axis = cross(low, now);
float d = dot(low, now);
float3 turned = v * d + cross(axis, v) + axis * dot(axis, v) / max(1.0 + d, 0.05);
return normalize(mul(Parameters.TangentToWorld, turned));
