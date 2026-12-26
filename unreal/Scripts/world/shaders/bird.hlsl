// A flying bird's wings (birds.py): the mesh holds them out flat (birds_make.py); the arm turns about the shoulder by Inner, the hand about the wrist by Inner + Outer, and Fold draws the hand
// back along the body. Root and Wrist are those joints' distances from the middle line. All in the bird's own frame, centimetres, the beak along +x; returns the offset there.
if (Wing < 0.5) return 0;
float side = Local.y < 0.0 ? -1.0 : 1.0, away = abs(Local.y);
float arm = clamp(away - Root, 0.0, Wrist - Root), hand = max(away - Wrist, 0.0);
float back = hand * sin(Fold);
hand *= cos(Fold);
float2 a = float2(cos(Inner), sin(Inner)), b = float2(cos(Inner + Outer), sin(Inner + Outer));
return float3(-back, side * (min(away, Root) + arm * a.x + hand * b.x) - Local.y, arm * a.y + hand * b.y);
