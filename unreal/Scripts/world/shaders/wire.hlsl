// The power line's conductors (built.py): 15 millimetres of aluminium, a tenth of a pixel wide at two hundred metres. Drawn at their true width they fall apart into dashes;
// so none is drawn thinner than LEAST of a rendered pixel, and what it gains in width it gives back as holes in its mask, dithered in time, which the upscaler averages to a
// fainter line. The lines never fade below FLOOR: a line of which every other point is missing in every picture is dashes again.
// Inputs: Away (from the camera, cm, without the offset), Normal (the vertex's, away from the wire's middle), Radius (cm). Outputs: the offset; Cover (the share of the drawn width).
const float LEAST = 0.85;
const float FLOOR = 0.42;
float pixel = 2.0 * length(Away) / (View.ViewToClip[1][1] * View.ViewSizeAndInvSize.y);
float drawn = max(Radius, 0.5 * LEAST * pixel);
Cover = max(sqrt(Radius / drawn), FLOOR);
return normalize(Normal) * (drawn - Radius);
