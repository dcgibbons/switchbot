// SwitchBot v1.0 Rev C — Two-Part 3D-Printed ASA Enclosure
// All coordinates derived directly from hardware/switchbot.kicad_pcb (99.0 x 96.0 mm).
//
// Coordinate convention inside this file:
//   X       = KiCad PCB X (0 .. 99.0 mm, left -> right)
//   Y       = pcb_h - KiCad PCB Y (0 .. 96.0 mm, bottom -> top; J1/J11/J12/J13 at Y=0, J3 at Y=96)
//   Z       = Vertical height from bottom of enclosure base exterior (Z=0)

part = "assembled";           // "base" | "lid" | "assembled" | "exploded"
print_orientation = true;     // When part == "lid", flip 180 deg around X for support-free face-down printing
lid_text_style = "debossed";  // "debossed" (0.6mm recessed for flat face-down print) | "embossed" (0.6mm raised)
wall_text_embossed = true;    // Raised +0.5mm labels on vertical connector/LED walls
use_heatset_inserts = false;  // false = captive M3 hex nuts on underside; true = M3x5 heat-set inserts (OD 4.2mm)
include_mounting_ears = true; // Side mounting flanges for M4/M5 bolts or zip ties
include_vent_slots = true;    // Passive upper-right convection vent slots
show_pcb_ghost = true;        // Show translucent PCB + connectors in assembled/exploded preview modes

$fn = 48;

// --- PCB & Component Mechanical Dimensions (mm) ---
pcb_w = 99.0;
pcb_h = 96.0;
pcb_t = 1.6;
pcb_tol = 0.5;                // XY radial clearance around PCB perimeter

// Convert KiCad Y-down coordinate to OpenSCAD Y-up coordinate
function ky(y_kicad) = pcb_h - y_kicad;

// Mounting holes H1..H4 (KiCad coords)
mh_coords = [
    [4.5,  ky(4.5)],          // H1 top-left
    [94.5, ky(4.5)],          // H2 top-right
    [4.5,  ky(91.5)],         // H3 bottom-left
    [94.5, ky(91.5)],         // H4 bottom-right
];

// --- Enclosure Stackup (mm) ---
floor_t = 2.4;
standoff_h = 5.0;             // Clears 3.18 mm Molex Micro-Fit 3.0 through-hole tails
pcb_z = floor_t + standoff_h; // 7.4 mm (PCB bottom)
pcb_top_z = pcb_z + pcb_t;    // 9.0 mm (PCB top)
inner_headroom = 13.0;        // Clears 9.91 mm Molex headers + mating plug latch release
inner_top_z = pcb_top_z + inner_headroom; // 22.0 mm (split line / lid underside)
lid_t = 3.4;
total_z = inner_top_z + lid_t; // 25.4 mm total outer height

wall_t = 2.6;
corner_r = 3.5;

inner_x0 = -pcb_tol;
inner_y0 = -pcb_tol;
inner_w = pcb_w + 2 * pcb_tol; // 100.0 mm
inner_h = pcb_h + 2 * pcb_tol; // 97.0 mm

outer_x0 = inner_x0 - wall_t;  // -3.1 mm
outer_y0 = inner_y0 - wall_t;  // -3.1 mm
outer_w = inner_w + 2 * wall_t; // 105.2 mm
outer_h = inner_h + 2 * wall_t; // 102.2 mm

// Alignment lip on lid underside
lip_h = 1.2;
lip_w = 1.1;
lip_clr = 0.20;

// M3 Fastener geometry (4x M3x20 SHCS + 4x M3 hex nuts)
m3_clr_d = 3.4;
m3_cbore_d = 6.0;
m3_cbore_depth = 3.1;         // Flush seat for standard 3.0 mm M3 SHCS head inside 3.4 mm lid plate
m3_nut_af = 5.65;             // Hex across flats (+0.15 mm ASA print allowance)
m3_nut_r = (m3_nut_af / 2) / cos(30); // ~3.26 mm circumradius
m3_nut_depth = 2.6;
nut_recess_z = 0.6;           // Bottom face of nut recess above base floor exterior
bridge_t = 0.2;               // Sacrificial 1-layer bridge above hex nut pocket (poke through with M3 screw)

// Connector U-slot cutouts in base walls: [x_center, width, label]
// Sized to F.Fab header width + ~2.4mm total clearance for plug insertion & shroud tolerances
molex_bottom = [
    [14.00,  9.8,  "PWR"],     // J1  (43045-0222, F.Fab 7.15 mm)
    [36.40, 24.8,  "INPUTS"],  // J11 (43045-1222, F.Fab 22.15 mm)
    [60.40, 12.8,  "CAN"],     // J12 (43045-0422, F.Fab 10.15 mm)
    [79.90, 15.8,  "RGB"],     // J13 (43045-0622, F.Fab 13.15 mm)
];
molex_top = [
    [28.00, 21.8, "OUTPUT 1-10"], // J3 (43045-1022, F.Fab 19.15 mm)
];
molex_z0 = pcb_top_z - 0.5;   // 8.5 mm (0.5 mm below PCB top so header seats flush with zero interference)

// USB-C cutout (J16 at X=0, KiCad Y=48.00)
usbc_y = ky(48.00);           // 48.00 mm
usbc_z = pcb_top_z + 1.63;    // 10.63 mm
usbc_w = 12.4;                // Plug overmold clearance width
usbc_h = 7.2;                 // Plug overmold clearance height

// Left-edge side-view LEDs (LED29 PWR, LED31 CAN, LED32 HB) -> 1.75 mm clear filament light pipes
side_leds = [
    [ky(58.00), "PWR"],
    [ky(64.00), "CAN"],
    [ky(70.00), "HB"],
];
side_led_z = pcb_top_z + 0.35; // 9.35 mm center of APA1606 lens
pipe_bore_d = 1.95;            // Press-fit for nominal 1.75 mm clear PETG/PC filament
pipe_stop_d = 1.35;            // Inner retaining aperture so filament cannot touch LED die

// Top-edge CH1..CH10 status LEDs (LED33..LED42 at KiCad Y=25.40) -> vertical 1.75 mm light pipes
top_leds_x = [13.0, 20.8, 28.6, 36.4, 44.2, 52.2, 60.0, 67.8, 75.6, 83.4];
top_led_y = ky(25.40);         // 70.60 mm
top_funnel_z0 = pcb_top_z + 2.2; // 11.2 mm (clears 0.8mm LED & 1.8mm Q1..Q10 by safe margin)

// RESET (SW2) & BOOT (SW1) tactile button pinholes
sw_reset = [69.20, ky(42.60)]; // [69.20, 53.40]
sw_boot  = [69.20, ky(51.00)]; // [69.20, 45.00]
btn_guide_z0 = pcb_top_z + 2.8; // 11.8 mm (1.3 mm above 1.5 mm actuator top)

// Text parameters
font_name = "Helvetica Neue:style=Bold";
lid_text_d = 0.6;
wall_text_d = 0.5;

// --- Utility Geometry ---
module rounded_rect_2d(x0, y0, w, h, r) {
    translate([x0 + r, y0 + r])
    minkowski() {
        square([w - 2*r, h - 2*r]);
        circle(r = r);
    }
}

module stadium_2d(w, h) {
    r = min(w, h) / 2 - 0.01;
    hull() {
        if (w >= h) {
            translate([-(w/2 - r), 0]) circle(r = r);
            translate([ (w/2 - r), 0]) circle(r = r);
        } else {
            translate([0, -(h/2 - r)]) circle(r = r);
            translate([0,  (h/2 - r)]) circle(r = r);
        }
    }
}

module rounded_box(x0, y0, z0, w, h, dz, r) {
    translate([0, 0, z0])
    linear_extrude(height = dz)
        rounded_rect_2d(x0, y0, w, h, r);
}

// --- Mounting Ears ---
module mounting_ears() {
    ear_thick = 4.0;
    ear_w = 14.0;             // along Y
    ear_protrude = 11.0;      // beyond outer wall
    slot_len = 3.2;           // total slot travel = 3.2 + 5.2 = 8.4 mm
    slot_d = 5.2;             // M4/M5 bolt clearance
    ear_ys = [ky(18.0), ky(80.0)]; // clear of USB-C (48), side LEDs (58-70), and RF antenna keepout (38-58)

    for (ey = ear_ys) {
        for (side = [-1, 1]) {
            x_edge = (side < 0) ? outer_x0 : (outer_x0 + outer_w);
            overlap = 1.5;    // Embeds 1.5 mm into outer side wall for a single manifold shell
            difference() {
                hull() {
                    translate([(side < 0) ? (x_edge - 2.0) : (x_edge - overlap), ey - ear_w/2, 0])
                        cube([2.0 + overlap, ear_w, ear_thick]);
                    translate([x_edge + side * (ear_protrude - 3.5), ey - (ear_w/2 - 3.5), 0])
                        cylinder(r = 3.5, h = ear_thick);
                    translate([x_edge + side * (ear_protrude - 3.5), ey + (ear_w/2 - 3.5), 0])
                        cylinder(r = 3.5, h = ear_thick);
                }
                // Elongated mounting slot
                hull() {
                    for (sy = [-slot_len/2, slot_len/2]) {
                        translate([x_edge + side * (ear_protrude - 5.2), ey + sy, -0.5])
                            cylinder(d = slot_d, h = ear_thick + 1.0);
                    }
                }
            }
        }
    }
}

// --- Side Wall Raised Embossed Labels ---
module base_wall_labels() {
    // Bottom wall (Y = outer_y0, facing -Y): label directly beneath each Molex cutout
    for (c = molex_bottom) {
        translate([c[0], outer_y0 + 0.05, 4.4])
        rotate([90, 0, 0])
        linear_extrude(height = wall_text_d)
            text(c[2], size = 3.2, font = font_name, halign = "center", valign = "center");
    }

    // Top wall (Y = outer_y0 + outer_h, facing +Y): OUTPUT 1-10 beside J3 cutout
    translate([65.0, outer_y0 + outer_h - 0.05, 11.5])
    rotate([90, 0, 180])
    linear_extrude(height = wall_text_d)
        text("OUTPUT 1-10 ->", size = 3.8, font = font_name, halign = "center", valign = "center");

    // Left wall (X = outer_x0, facing -X): USB-C above J16, vertical PWR/CAN/HB above light pipes
    translate([outer_x0 + 0.05, usbc_y, 17.6])
    rotate([90, 0, -90])
    linear_extrude(height = wall_text_d)
        text("USB-C", size = 3.3, font = font_name, halign = "center", valign = "center");

    for (led = side_leds) {
        translate([outer_x0 + 0.05, led[0], 12.2])
        rotate([90, 0, -90])
        rotate([0, 0, 90])
        linear_extrude(height = wall_text_d)
            text(led[1], size = 2.7, font = font_name, halign = "left", valign = "center");
    }
}

// --- Enclosure Base ---
module enclosure_base() {
    difference() {
        union() {
            // Outer shell (floor + 4 walls)
            difference() {
                rounded_box(outer_x0, outer_y0, 0, outer_w, outer_h, inner_top_z, corner_r);
                rounded_box(inner_x0, inner_y0, floor_t, inner_w, inner_h, inner_top_z - floor_t + 1.0, max(1.0, corner_r - wall_t));
            }

            // 4x corner PCB standoffs (extend to z = pcb_z)
            for (pt = mh_coords) {
                translate([pt[0], pt[1], floor_t - 0.1])
                    cylinder(d = 6.8, h = standoff_h + 0.1);
            }

            // Optional mounting ears
            if (include_mounting_ears)
                mounting_ears();

            // Raised embossed labels on exterior walls
            if (wall_text_embossed)
                base_wall_labels();
        }

        // 4x mounting through-holes + underside captive hex-nut pockets (or heat-set bores)
        for (pt = mh_coords) {
            if (use_heatset_inserts) {
                // M3x5 heat-set insert installed from top of standoff
                translate([pt[0], pt[1], floor_t + standoff_h - 5.2])
                    cylinder(d = 4.2, h = 5.4);
                translate([pt[0], pt[1], -0.5])
                    cylinder(d = m3_clr_d, h = floor_t + 1.0);
            } else {
                // Underside captive M3 hex-nut pocket with printable 0.2 mm sacrificial bridge layer
                translate([pt[0], pt[1], -0.1])
                    cylinder(r = m3_nut_r, h = nut_recess_z + m3_nut_depth + 0.1, $fn = 6);
                translate([pt[0], pt[1], nut_recess_z + m3_nut_depth + bridge_t])
                    cylinder(d = m3_clr_d, h = pcb_z + 1.0);
            }
        }

        // Bottom-wall Molex Micro-Fit 3.0 U-slots (open at split line Z = inner_top_z -> 0 supports)
        for (c = molex_bottom) {
            translate([c[0] - c[1]/2, outer_y0 - 1.0, molex_z0])
                cube([c[1], wall_t + 2.0, inner_top_z - molex_z0 + 1.0]);
        }

        // Top-wall Molex Micro-Fit 3.0 U-slot (J3 OUTPUT 1-10)
        for (c = molex_top) {
            translate([c[0] - c[1]/2, inner_y0 + inner_h - 1.0, molex_z0])
                cube([c[1], wall_t + 2.0, inner_top_z - molex_z0 + 1.0]);
        }

        // Left-wall USB-C opening with horizontal stadium exterior chamfer
        translate([outer_x0 - 0.5, usbc_y, usbc_z])
        rotate([0, 90, 0])
        linear_extrude(height = wall_t + 1.5)
            stadium_2d(usbc_h, usbc_w);

        hull() {
            translate([outer_x0 - 0.1, usbc_y, usbc_z])
            rotate([0, 90, 0])
            linear_extrude(height = 0.05)
                stadium_2d(usbc_h + 1.4, usbc_w + 1.4);
            translate([outer_x0 + 0.75, usbc_y, usbc_z])
            rotate([0, 90, 0])
            linear_extrude(height = 0.05)
                stadium_2d(usbc_h, usbc_w);
        }

        // Left-wall 3x side-view LED light-pipe bores (1.75 mm clear filament + inner stop)
        for (led = side_leds) {
            // Outer press-fit section stopping 0.6 mm before inner wall face
            translate([outer_x0 - 0.5, led[0], side_led_z])
            rotate([0, 90, 0])
                cylinder(d = pipe_bore_d, h = wall_t - 0.6 + 0.5);
            // Inner aperture stop (prevents filament from pressing onto LED)
            translate([inner_x0 - 1.0, led[0], side_led_z])
            rotate([0, 90, 0])
                cylinder(d = pipe_stop_d, h = 1.6);
        }

        // Right-wall upper convection ventilation slots (clear of antenna keepout Y=38..58? Wait: centered around PCB X=99)
        if (include_vent_slots) {
            for (vy = [ky(29.0), ky(33.5), ky(63.5), ky(68.0), ky(72.5)]) {
                translate([inner_x0 + inner_w - 0.5, vy, 16.5])
                rotate([0, 90, 0])
                linear_extrude(height = wall_t + 1.5)
                    stadium_2d(5.2, 2.0);
            }
        }
    }
}

// --- Lid Text Artwork (positioned in XY of PCB frame, at Z=0..lid_text_d before flip) ---
module lid_text_2d() {
    // Top title
    translate([65.5, ky(6.5)])
        text("SWITCHBOT v1.0", size = 3.5, font = font_name, halign = "center", valign = "center");

    // Top connector legend (J3)
    translate([28.0, ky(6.5)])
        text("OUTPUT 1-10", size = 3.4, font = font_name, halign = "center", valign = "center");

    // Channel numbers 1..10 directly above LED33..42 light pipes
    for (i = [0 : len(top_leds_x) - 1]) {
        translate([top_leds_x[i], ky(19.2)])
            text(str(i + 1), size = 3.4, font = font_name, halign = "center", valign = "center");
    }

    // Left-edge USB-C & status LED legends on lid face
    translate([2.8, usbc_y])
        text("USB-C", size = 3.0, font = font_name, halign = "left", valign = "center");
    for (led = side_leds) {
        translate([2.8, led[0]])
            text(led[1], size = 3.0, font = font_name, halign = "left", valign = "center");
    }

    // RESET & BOOT pinhole labels
    translate([sw_reset[0] + 4.0, sw_reset[1]])
        text("RESET", size = 3.0, font = font_name, halign = "left", valign = "center");
    translate([sw_boot[0] + 4.0, sw_boot[1]])
        text("BOOT", size = 3.0, font = font_name, halign = "left", valign = "center");

    // Bottom connector legends on lid edge
    translate([14.0, ky(89.5)])
        text("PWR", size = 3.1, font = font_name, halign = "center", valign = "center");
    translate([36.4, ky(89.5)])
        text("INPUTS", size = 3.1, font = font_name, halign = "center", valign = "center");
    translate([60.4, ky(89.5)])
        text("CAN-IHS", size = 3.1, font = font_name, halign = "center", valign = "center");
    translate([79.9, ky(89.5)])
        text("5V RGB", size = 3.1, font = font_name, halign = "center", valign = "center");
}

// --- Alignment Lip Segments (clean continuous ribs along uninterrupted wall spans) ---
module lid_alignment_lip() {
    lip_x0 = inner_x0 + lip_clr;
    lip_y0 = inner_y0 + lip_clr;
    lip_x1 = inner_x0 + inner_w - lip_clr;
    lip_y1 = inner_y0 + inner_h - lip_clr;
    lip_z = inner_top_z - lip_h;

    // Left wall rib (between H1 & H3 bosses)
    translate([lip_x0, 10.0, lip_z])
        cube([lip_w, pcb_h - 20.0, lip_h + 0.1]);

    // Right wall rib (between H2 & H4 bosses)
    translate([lip_x1 - lip_w, 10.0, lip_z])
        cube([lip_w, pcb_h - 20.0, lip_h + 0.1]);

    // Top wall rib (right of J3 OUTPUT 1-10 cutout up to H2 boss)
    translate([41.0, lip_y1 - lip_w, lip_z])
        cube([48.0, lip_w, lip_h + 0.1]);
}

// --- Enclosure Lid (built in assembled world coords: inner_top_z .. total_z) ---
module enclosure_lid_assembled() {
    difference() {
        union() {
            // Top plate
            rounded_box(outer_x0, outer_y0, inner_top_z, outer_w, outer_h, lid_t, corner_r);

            // Alignment step lip
            lid_alignment_lip();

            // 4x clamping boss columns down to pcb_top_z + 0.1 mm (7.2mm OD encloses 6.0mm cbore cleanly)
            for (pt = mh_coords) {
                translate([pt[0], pt[1], pcb_top_z + 0.1])
                    cylinder(d = 7.2, h = inner_top_z - (pcb_top_z + 0.1) + 0.5);
            }

            // 10x CH1..CH10 integrated light-baffle funnels (eliminates cross-bleed & guides filament)
            for (lx = top_leds_x) {
                translate([lx, top_led_y, top_funnel_z0])
                    cylinder(d1 = 3.4, d2 = 4.2, h = inner_top_z - top_funnel_z0 + 0.1);
            }

            // 2x RESET/BOOT button pinhole guide sleeves
            for (bp = [sw_reset, sw_boot]) {
                translate([bp[0], bp[1], btn_guide_z0])
                    cylinder(d = 4.2, h = inner_top_z - btn_guide_z0 + 0.1);
            }

            // Embossed top-lid text if selected
            if (lid_text_style == "embossed") {
                translate([0, 0, total_z - 0.05])
                linear_extrude(height = lid_text_d + 0.05)
                    lid_text_2d();
            }
        }

        // 4x M3 clearance holes + socket-head counterbores from top
        for (pt = mh_coords) {
            translate([pt[0], pt[1], pcb_top_z - 0.5])
                cylinder(d = m3_clr_d, h = (total_z - pcb_top_z) + 1.0);
            translate([pt[0], pt[1], total_z - m3_cbore_depth])
                cylinder(d = m3_cbore_d, h = m3_cbore_depth + 0.5);
        }

        // 10x CH1..CH10 vertical 1.75 mm filament light-pipe bores + inner 1.35 mm stop aperture
        for (lx = top_leds_x) {
            // Main press-fit filament bore from top down to 0.8 mm above funnel bottom
            translate([lx, top_led_y, top_funnel_z0 + 0.8])
                cylinder(d = pipe_bore_d, h = total_z - (top_funnel_z0 + 0.8) + 0.5);
            // Bottom optical aperture stop
            translate([lx, top_led_y, top_funnel_z0 - 0.5])
                cylinder(d = pipe_stop_d, h = 1.6);
        }

        // 2x RESET / BOOT button access pinholes (2.2 mm paperclip / hex-key clearance)
        for (bp = [sw_reset, sw_boot]) {
            translate([bp[0], bp[1], btn_guide_z0 - 0.5])
                cylinder(d = 2.2, h = total_z - btn_guide_z0 + 1.0);
        }

        // Shallow thumb-latch access notches on outer lid edge over each Molex cutout
        for (c = molex_bottom) {
            translate([c[0] - (c[1]/2 - 0.5), outer_y0 - 0.5, inner_top_z - 0.1])
                cube([c[1] - 1.0, wall_t * 0.75 + 0.5, 1.3]);
        }
        for (c = molex_top) {
            translate([c[0] - (c[1]/2 - 0.5), outer_y0 + outer_h - wall_t * 0.75, inner_top_z - 0.1])
                cube([c[1] - 1.0, wall_t * 0.75 + 0.5, 1.3]);
        }

        // Debossed top-lid text (default: 0.6mm recessed for zero-support flat face-down printing)
        if (lid_text_style == "debossed") {
            translate([0, 0, total_z - lid_text_d])
            linear_extrude(height = lid_text_d + 0.2)
                lid_text_2d();
        }
    }
}

// --- Ghost PCB Reference Model (preview only) ---
module pcb_ghost() {
    // FR-4 board
    color([0.08, 0.45, 0.18, 0.75])
    difference() {
        translate([0, 0, pcb_z])
            cube([pcb_w, pcb_h, pcb_t]);
        for (pt = mh_coords) {
            translate([pt[0], pt[1], pcb_z - 0.5])
                cylinder(d = 3.2, h = pcb_t + 1.0);
        }
    }

    // Molex headers (9.91mm tall max)
    color([0.15, 0.15, 0.17, 0.9]) {
        translate([14.00 - 6.65/2, 0.5, pcb_top_z]) cube([6.65, 9.9, 8.2]);
        translate([36.40 - 21.65/2, 0.5, pcb_top_z]) cube([21.65, 9.9, 8.2]);
        translate([60.40 - 9.65/2, 0.5, pcb_top_z]) cube([9.65, 9.9, 8.2]);
        translate([79.90 - 12.65/2, 0.5, pcb_top_z]) cube([12.65, 9.9, 8.2]);
        translate([28.00 - 18.65/2, pcb_h - 10.4, pcb_top_z]) cube([18.65, 9.9, 8.2]);
    }

    // USB-C shell
    color([0.8, 0.82, 0.85, 0.95])
        translate([-0.15, usbc_y - 4.47, pcb_top_z]) cube([7.6, 8.94, 3.26]);

    // ESP32-S3-WROOM-1 module (incl. antenna overhang)
    color([0.75, 0.77, 0.80, 0.9])
        translate([73.0, ky(57.0), pcb_top_z]) cube([25.5, 18.0, 3.2]);

    // 10x CH LEDs
    color([0.1, 0.95, 0.25, 0.95])
    for (lx = top_leds_x) {
        translate([lx - 1.0, top_led_y - 0.6, pcb_top_z]) cube([2.0, 1.2, 0.8]);
    }

    // Side LEDs
    color([0.1, 0.95, 0.25, 0.95])
    for (led = side_leds) {
        translate([0.2, led[0] - 0.8, pcb_top_z]) cube([1.0, 1.6, 0.8]);
    }
}

// --- Top-Level Part Selection ---
if (part == "base") {
    color([0.22, 0.24, 0.27])
        enclosure_base();
} else if (part == "lid") {
    color([0.28, 0.30, 0.34])
    if (print_orientation) {
        translate([0, outer_y0 + outer_h + outer_y0, total_z])
        rotate([180, 0, 0])
            enclosure_lid_assembled();
    } else {
        enclosure_lid_assembled();
    }
} else if (part == "assembled") {
    color([0.22, 0.24, 0.27])
        enclosure_base();
    color([0.28, 0.30, 0.34, 0.92])
        enclosure_lid_assembled();
    if (show_pcb_ghost)
        pcb_ghost();
} else if (part == "exploded") {
    color([0.22, 0.24, 0.27])
        enclosure_base();
    if (show_pcb_ghost)
        translate([0, 0, 10.0])
            pcb_ghost();
    color([0.28, 0.30, 0.34])
        translate([0, 0, 22.0])
            enclosure_lid_assembled();
}
