// EXAMPLE SIMULATION BRACKET. NOT A FIT-VERIFIED PRINT DESIGN.
// Units mm. Local origin matches front_camera_bracket in the URDF.
length=50.0; width=40.0; height=30.0; thickness=3.0;
union() {
  translate([0,-width/2,0]) cube([length,width,thickness]);
  translate([length-thickness,-width/2,thickness]) cube([thickness,width,height]);
}
// Add measured holes, clearances, ribs and inserts before physical use.
