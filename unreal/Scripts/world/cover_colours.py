"""The ground cover's colours: linear reflectances of single leaves, stems, heads and petals, dark to light, young to old.

Measured from photographs of the place (Mormon Row meadow in July, the park road's verge) against things of known reflectance in the same picture
(the pale dirt road 0.23, old asphalt 0.14), then checked by rendering the meadow and comparing the means again. A stop is (u, (red, green, blue)).
Every row runs from fresh (u 0) through yellowed to dried (u 1), so that a blade's own tip can brown by moving along u.
"""

ROWS = {
    # ---- the meadow's grasses
    "bluegrass": {"what": "leaf blades of bluegrass and mixed sward", "stops": [(0.0, (0.043, 0.080, 0.013)), (0.25, (0.072, 0.121, 0.018)), (0.5, (0.118, 0.171, 0.027)), (0.7, (0.197, 0.223, 0.043)), (0.85, (0.340, 0.292, 0.114)), (1.0, (0.390, 0.292, 0.142))]},
    "brome": {"what": "leaf blades of smooth brome, fresh light green", "stops": [(0.0, (0.052, 0.097, 0.015)), (0.25, (0.086, 0.147, 0.022)), (0.5, (0.138, 0.202, 0.032)), (0.7, (0.220, 0.248, 0.050)), (0.85, (0.365, 0.310, 0.125)), (1.0, (0.420, 0.312, 0.157))]},
    "fescue": {"what": "fine rolled leaves of Idaho fescue, grey-green", "stops": [(0.0, (0.056, 0.085, 0.030)), (0.25, (0.089, 0.124, 0.044)), (0.5, (0.138, 0.168, 0.063)), (0.7, (0.210, 0.212, 0.083)), (0.85, (0.345, 0.292, 0.144)), (1.0, (0.400, 0.310, 0.173))]},
    "wheat": {"what": "leaf blades of the wheatgrasses, blue-green with bloom", "stops": [(0.0, (0.068, 0.101, 0.040)), (0.25, (0.105, 0.147, 0.058)), (0.5, (0.160, 0.200, 0.080)), (0.7, (0.232, 0.242, 0.100)), (0.85, (0.360, 0.312, 0.155)), (1.0, (0.410, 0.320, 0.180))]},
    "straw": {"what": "last year's leaves and stems: golden, bleached, grey, rotten", "columns": "u 0 golden, 0.3 pale, 0.7 grey, 1 dark brown", "stops": [(0.0, (0.400, 0.302, 0.165)), (0.25, (0.430, 0.345, 0.215)), (0.5, (0.370, 0.302, 0.203)), (0.75, (0.264, 0.216, 0.150)), (1.0, (0.150, 0.117, 0.081))]},
    "culm": {"what": "flowering stems, green to tan", "stops": [(0.0, (0.115, 0.180, 0.052)), (0.35, (0.180, 0.220, 0.072)), (0.65, (0.300, 0.258, 0.112)), (1.0, (0.440, 0.330, 0.175))]},
    "brome_head": {"what": "brome panicle: green, purplish, golden, pale", "stops": [(0.0, (0.170, 0.190, 0.070)), (0.25, (0.225, 0.180, 0.095)), (0.5, (0.300, 0.216, 0.112)), (0.75, (0.370, 0.280, 0.154)), (1.0, (0.410, 0.338, 0.218))]},
    "russet_head": {"what": "dense russet panicles of redtop and reedgrass", "stops": [(0.0, (0.200, 0.160, 0.065)), (0.35, (0.330, 0.170, 0.065)), (0.7, (0.430, 0.235, 0.090)), (1.0, (0.500, 0.350, 0.170))]},
    "bluegrass_head": {"what": "bluegrass panicle: green, purplish, russet, tan", "stops": [(0.0, (0.135, 0.158, 0.070)), (0.3, (0.185, 0.135, 0.095)), (0.6, (0.285, 0.188, 0.115)), (1.0, (0.430, 0.315, 0.190))]},
    "fescue_head": {"what": "fescue and Junegrass heads: silvery green to straw", "stops": [(0.0, (0.170, 0.190, 0.095)), (0.4, (0.225, 0.191, 0.106)), (0.7, (0.285, 0.215, 0.120)), (1.0, (0.350, 0.278, 0.175))]},
    "wheat_head": {"what": "wheatgrass spikes: blue-green to straw", "stops": [(0.0, (0.140, 0.178, 0.095)), (0.4, (0.205, 0.198, 0.107)), (0.7, (0.290, 0.228, 0.127)), (1.0, (0.355, 0.287, 0.181))]},
    "timothy_head": {"what": "timothy heads: grey-green to tan", "stops": [(0.0, (0.150, 0.190, 0.095)), (0.5, (0.215, 0.208, 0.130)), (1.0, (0.370, 0.285, 0.170))]},
    "forb": {"what": "small broad leaves in the sward", "stops": [(0.0, (0.046, 0.076, 0.016)), (0.4, (0.082, 0.124, 0.027)), (0.75, (0.205, 0.215, 0.052)), (1.0, (0.330, 0.215, 0.090))]},
    "bunch": {"what": "leaves of the dry bunchgrasses: grey-green to straw", "stops": [(0.0, (0.078, 0.112, 0.028)), (0.3, (0.140, 0.172, 0.048)), (0.55, (0.255, 0.240, 0.100)), (0.8, (0.410, 0.330, 0.190)), (1.0, (0.480, 0.395, 0.268))]},
    # ---- the verge
    "cheat": {"what": "cheatgrass leaves and stems: green, purple-red, tan", "stops": [(0.0, (0.100, 0.150, 0.045)), (0.35, (0.210, 0.125, 0.070)), (0.65, (0.340, 0.215, 0.120)), (1.0, (0.480, 0.370, 0.220))]},
    "cheat_head": {"what": "cheatgrass heads: green, wine red, russet, straw", "stops": [(0.0, (0.150, 0.170, 0.075)), (0.35, (0.235, 0.100, 0.080)), (0.65, (0.380, 0.225, 0.135)), (1.0, (0.540, 0.425, 0.265))]},
    "foxtail": {"what": "foxtail barley leaves and stems", "stops": [(0.0, (0.080, 0.120, 0.045)), (0.4, (0.128, 0.165, 0.065)), (0.75, (0.265, 0.238, 0.110)), (1.0, (0.420, 0.330, 0.185))]},
    "foxtail_awn": {"what": "a brush of foxtail barley's awns, darker than one awn by the light that is lost between them: pale green, rosy, silver straw", "stops": [(0.0, (0.185, 0.215, 0.110)), (0.35, (0.225, 0.185, 0.115)), (0.7, (0.290, 0.245, 0.155)), (1.0, (0.350, 0.300, 0.205))]},
    "clover_leaf": {"what": "sweet clover leaves and stems", "stops": [(0.0, (0.062, 0.100, 0.030)), (0.45, (0.098, 0.148, 0.044)), (0.8, (0.190, 0.196, 0.064)), (1.0, (0.330, 0.255, 0.115))]},
    "clover_flower": {"what": "yellow sweet clover racemes", "stops": [(0.0, (0.560, 0.470, 0.030)), (0.6, (0.700, 0.540, 0.050)), (1.0, (0.520, 0.380, 0.130))]},
    "plantain": {"what": "plantain leaves", "stops": [(0.0, (0.060, 0.098, 0.024)), (0.4, (0.092, 0.142, 0.036)), (0.75, (0.180, 0.182, 0.056)), (1.0, (0.300, 0.200, 0.095))]},
    "plantain_spike": {"what": "plantain seed spikes: green to brown", "stops": [(0.0, (0.120, 0.150, 0.060)), (0.5, (0.170, 0.140, 0.075)), (1.0, (0.210, 0.130, 0.080))]},
    "dandelion": {"what": "dandelion leaves and stalks", "stops": [(0.0, (0.058, 0.100, 0.020)), (0.4, (0.095, 0.150, 0.032)), (0.7, (0.185, 0.198, 0.064)), (1.0, (0.330, 0.205, 0.130))]},
    "dandelion_flower": {"what": "dandelion heads", "stops": [(0.0, (0.800, 0.560, 0.006)), (1.0, (0.820, 0.640, 0.020))]},
    "dandelion_globe": {"what": "seed globes of dandelion and salsify", "stops": [(0.0, (0.620, 0.600, 0.540)), (1.0, (0.480, 0.420, 0.330))]},
    "mustard": {"what": "mustard leaves and stems", "stops": [(0.0, (0.078, 0.118, 0.040)), (0.4, (0.120, 0.165, 0.055)), (0.75, (0.210, 0.210, 0.084)), (1.0, (0.330, 0.260, 0.135))]},
    "mustard_flower": {"what": "mustard flowers", "stops": [(0.0, (0.720, 0.600, 0.020)), (1.0, (0.780, 0.690, 0.100))]},
    "sorrel": {"what": "sheep sorrel: green leaves, red flower stalks", "columns": "u 0 leaf green, 0.4 to 0.8 the red stalks, 1 rusty brown", "stops": [(0.0, (0.090, 0.135, 0.035)), (0.25, (0.180, 0.130, 0.045)), (0.45, (0.310, 0.105, 0.050)), (0.75, (0.340, 0.070, 0.040)), (1.0, (0.220, 0.085, 0.045))]},
    "dry_stalk": {"what": "last year's weed stalks: tan, brown, grey", "stops": [(0.0, (0.320, 0.235, 0.145)), (0.5, (0.215, 0.155, 0.100)), (1.0, (0.130, 0.100, 0.075))]},
    # ---- the wildflowers
    "balsam_leaf": {"what": "arrowleaf balsamroot leaves, silvery green", "stops": [(0.0, (0.110, 0.156, 0.076)), (0.35, (0.165, 0.218, 0.112)), (0.7, (0.262, 0.288, 0.158)), (1.0, (0.390, 0.310, 0.150))]},
    "leaf_rib": {"what": "pale midribs of broad leaves", "stops": [(0.0, (0.230, 0.280, 0.150)), (0.5, (0.330, 0.350, 0.205)), (1.0, (0.430, 0.360, 0.210))]},
    "balsam_ray": {"what": "balsamroot ray petals", "stops": [(0.0, (0.640, 0.385, 0.006)), (0.6, (0.700, 0.455, 0.012)), (1.0, (0.520, 0.310, 0.055))]},
    "balsam_disc": {"what": "balsamroot discs: yellow to brown", "stops": [(0.0, (0.600, 0.360, 0.020)), (0.5, (0.420, 0.230, 0.025)), (1.0, (0.170, 0.095, 0.035))]},
    "lupine_leaf": {"what": "silvery lupine leaves and stems", "stops": [(0.0, (0.092, 0.135, 0.054)), (0.4, (0.142, 0.188, 0.078)), (0.75, (0.215, 0.232, 0.100)), (1.0, (0.335, 0.280, 0.135))]},
    "lupine_flower": {"what": "lupine flowers: violet blue, lilac, spent", "stops": [(0.0, (0.140, 0.100, 0.330)), (0.35, (0.235, 0.185, 0.440)), (0.7, (0.395, 0.335, 0.580)), (0.85, (0.510, 0.465, 0.600)), (1.0, (0.360, 0.300, 0.230))]},
    "paint_leaf": {"what": "paintbrush leaves and stems", "stops": [(0.0, (0.066, 0.106, 0.034)), (0.45, (0.110, 0.140, 0.050)), (0.8, (0.185, 0.115, 0.064)), (1.0, (0.240, 0.090, 0.055))]},
    "paint_bract": {"what": "paintbrush bracts: scarlet to orange", "stops": [(0.0, (0.480, 0.045, 0.030)), (0.5, (0.620, 0.095, 0.052)), (1.0, (0.730, 0.215, 0.095))]},
    "yarrow_leaf": {"what": "yarrow leaves and stems, grey-green", "stops": [(0.0, (0.082, 0.115, 0.048)), (0.45, (0.128, 0.165, 0.072)), (1.0, (0.230, 0.210, 0.112))]},
    "yarrow_flower": {"what": "yarrow flower heads: white to cream", "stops": [(0.0, (0.760, 0.755, 0.690)), (0.7, (0.700, 0.660, 0.550)), (1.0, (0.480, 0.380, 0.250))]},
    "geranium_leaf": {"what": "sticky geranium leaves and stems", "stops": [(0.0, (0.064, 0.100, 0.028)), (0.45, (0.106, 0.150, 0.046)), (0.75, (0.190, 0.168, 0.060)), (1.0, (0.270, 0.110, 0.055))]},
    "geranium_petal": {"what": "sticky geranium petals", "stops": [(0.0, (0.480, 0.190, 0.390)), (0.5, (0.590, 0.310, 0.510)), (1.0, (0.730, 0.520, 0.680))]},
    "buckwheat_leaf": {"what": "sulphur buckwheat leaves", "stops": [(0.0, (0.088, 0.122, 0.048)), (0.5, (0.132, 0.162, 0.072)), (0.8, (0.215, 0.158, 0.074)), (1.0, (0.250, 0.100, 0.055))]},
    "buckwheat_flower": {"what": "buckwheat umbels: sulphur, cream, peach, rust", "stops": [(0.0, (0.720, 0.620, 0.130)), (0.35, (0.760, 0.670, 0.350)), (0.7, (0.640, 0.370, 0.200)), (1.0, (0.420, 0.150, 0.075))]},
    # ---- on the ground
    "litter": {"what": "fallen leaves of trees and forbs", "stops": [(0.0, (0.340, 0.225, 0.110)), (0.4, (0.230, 0.140, 0.075)), (0.75, (0.150, 0.095, 0.060)), (1.0, (0.200, 0.170, 0.135))]},
    "pebble": {"what": "river pebbles", "columns": "u: single stones, no order: light grey, grey, rosy, tan, dark", "stops": [(0.0, (0.350, 0.340, 0.315)), (0.25, (0.210, 0.208, 0.200)), (0.5, (0.300, 0.220, 0.180)), (0.75, (0.350, 0.285, 0.200)), (1.0, (0.120, 0.120, 0.122))]},
    # ---- added in 0.98, at the end: a mesh stores the place of its row
    "glaucous": {"what": "leaves and stems of intermediate wheatgrass, blue-green with a bloom (photographs of the highway's shoulder near Moose: R/G 0.65, B/G 0.6 to 0.75)", "stops": [(0.0, (0.070, 0.112, 0.082)), (0.25, (0.104, 0.162, 0.114)), (0.5, (0.150, 0.215, 0.140)), (0.7, (0.228, 0.258, 0.140)), (0.85, (0.360, 0.312, 0.160)), (1.0, (0.420, 0.330, 0.190))]},
    "dead_foot": {"what": "dead leaves at the foot of roadside grasses: orange, rusty, dark", "stops": [(0.0, (0.430, 0.270, 0.125)), (0.4, (0.340, 0.190, 0.085)), (0.75, (0.215, 0.120, 0.062)), (1.0, (0.110, 0.070, 0.045))]},
    "needle_dead": {"what": "fallen pine needles: orange-brown, brown, grey", "stops": [(0.0, (0.330, 0.165, 0.070)), (0.4, (0.255, 0.140, 0.070)), (0.75, (0.190, 0.130, 0.085)), (1.0, (0.230, 0.190, 0.145))]},
    "cone": {"what": "pine cones and bark scales: weathered ends, brown, the dark inside", "stops": [(0.0, (0.250, 0.195, 0.145)), (0.4, (0.220, 0.145, 0.090)), (0.75, (0.150, 0.095, 0.060)), (1.0, (0.060, 0.040, 0.028))]},
    "whortle": {"what": "grouse whortleberry: bright small leaves, old ones red", "stops": [(0.0, (0.070, 0.120, 0.022)), (0.35, (0.110, 0.170, 0.032)), (0.7, (0.200, 0.215, 0.050)), (0.85, (0.260, 0.110, 0.045)), (1.0, (0.280, 0.070, 0.040))]},
    "clod": {"what": "clods of the dry meadow's soil", "stops": [(0.0, (0.265, 0.195, 0.130)), (0.5, (0.205, 0.148, 0.098)), (1.0, (0.140, 0.100, 0.066))]},
    "barley_head": {"what": "ears and awns of barley: green, green-gold, golden, bleached", "stops": [(0.0, (0.190, 0.225, 0.085)), (0.35, (0.285, 0.270, 0.112)), (0.7, (0.400, 0.315, 0.145)), (1.0, (0.500, 0.385, 0.200))]},
    "barley_leaf": {"what": "leaves and stems of barley, green to straw", "stops": [(0.0, (0.072, 0.118, 0.036)), (0.3, (0.120, 0.172, 0.050)), (0.6, (0.220, 0.235, 0.075)), (0.8, (0.360, 0.305, 0.130)), (1.0, (0.440, 0.340, 0.180))]},
}
