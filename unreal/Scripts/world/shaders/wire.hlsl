// Lines thinner than a pixel (built.py): the power line's conductors, 15 millimetres of aluminium, a twentieth of a pixel wide at two hundred metres, and the ropes of the loop and
// the bridge. Drawn at their true width they fall apart into dashes; so none is drawn thinner than LEAST of a rendered pixel. What a conductor gains in width it gives back in
// opacity (Share, 0.93). A rope, which lies in a modelled one and has to hide its dashes, gives it back as holes in its mask, dithered in time, which the upscaler averages to a
// fainter line (Cover), and never fades below FLOOR: a line of which every other point is missing in every picture is dashes again.
// Inputs: Away (from the camera, cm, without the offset), Normal (the vertex's, away from the wire's middle), Radius (cm). Outputs: the offset; Cover; Share.
const float LEAST = 1.15;   // under one pixel a sloping line misses every few columns, and in a moving picture nothing averages that away (0.93)
const float FLOOR = 0.80;
float pixel = 2.0 * length(Away) / (View.ViewToClip[1][1] * View.ViewSizeAndInvSize.y);
float drawn = max(Radius, 0.5 * LEAST * pixel);
Cover = max(sqrt(Radius / drawn), FLOOR);
Share = pow(saturate(Radius / drawn), 0.75);   // a little more than its true share: the eye follows a line that no single point shows
return normalize(Normal) * (drawn - Radius);
