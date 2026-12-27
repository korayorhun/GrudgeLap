// A flying bird's wings (birds.py): the mesh holds them out flat (birds_make.py); the arm turns about the shoulder by Inner, the hand about the wrist by Inner + Outer, and Fold draws the hand
// back along the body. Root and Wrist are those joints' distances from the middle line. All in the bird's own frame, centimetres, the beak along +x; returns the offset there.
// Wing: 1 on the wings, a quarter on the tail, 0 on the body. A sheet of feathers is three millimetres thick: seen from its edge thirty metres off, a twentieth of a pixel, it broke into dashes that came and went.
// So wings and tail are kept a rendered pixel thick, as the power lines are (wire.hlsl, 0.98). Away: from the camera, cm, without the offset.
if (Wing < 0.1) return 0;
float3 above = TransformLocalVectorToWorld(Parameters, float3(0.0, 0.0, 1.0));
float pixel = 2.0 * length(Away) / (View.ViewToClip[1][1] * View.ViewSizeAndInvSize.y) / max(length(above), 0.01);
float thick = clamp(0.5 * 1.15 * pixel - 0.15, 0.0, 12.0) * (dot(Parameters.TangentToWorld[2], above) < 0.0 ? -1.0 : 1.0);
if (Wing < 0.5) return float3(0.0, 0.0, thick);
float side = Local.y < 0.0 ? -1.0 : 1.0, away = abs(Local.y);
float arm = clamp(away - Root, 0.0, Wrist - Root), hand = max(away - Wrist, 0.0);
float back = hand * sin(Fold);
hand *= cos(Fold);
float2 a = float2(cos(Inner), sin(Inner)), b = float2(cos(Inner + Outer), sin(Inner + Outer));
float2 up = hand > 0.0 ? float2(-b.y, b.x) : float2(-a.y, a.x);
return float3(-back, side * (min(away, Root) + arm * a.x + hand * b.x + thick * up.x) - Local.y, arm * a.y + hand * b.y + thick * up.y);
