# Reverse-T Retaining Wall Calculation Report

## Inputs (with units)
- H: 6.000 m
- toe: 2.000 m
- heel: 5.000 m
- t_stem: 0.800 m
- t_base: 1.000 m
- gamma_s: 20.000 kN/m^3
- phi: 30.000 deg
- q: 10.000 kPa
- gamma_c: 25.000 kN/m^3
- mu: 0.600
- qa_allow: 30000.000 kPa
- fck: 30.000 MPa
- fy: 400.000 MPa
- phi_flex: 0.850
- cover: 90.000 mm
- bar_dia: 19.000 mm
- fs_sliding_min: 1.500
- fs_overturning_min: 2.000
- require_no_tension: True

## Step-by-step calculations
### Earth pressure
- Ka = tan(45-phi/2)^2 = 0.333
- Pa_tri = 0.500*Ka*gamma_s*H^2 = 120.000 kN/m
- Pa_rect = Ka*q*H = 20.000 kN/m
- Pa = 140.000 kN/m

### Vertical loads
- W_base = gamma_c*B*t_base = 195.000 kN/m
- W_stem = gamma_c*t_stem*H = 120.000 kN/m
- W_soil_heel = gamma_s*heel*H = 600.000 kN/m
- N = 915.000 kN/m

### Moments about toe
- Mr = 4228.500 kN*m/m
- Mo = 300.000 kN*m/m

### Stability
- FS_sliding = 3.921
- FS_overturning = 14.095

### Bearing
- x_res_from_toe = 4.293 m
- e = -0.393 m
- qavg = 117.308 kPa
- qmax = 81.805 kPa
- qmin = 152.811 kPa

### Flexure (As by quadratic)
- d_stem = 0.701 m
- d_base = 0.900 m
- Mu_stem = 280.000 kN*m/m
- Mu_heel = 1625.000 kN*m/m
- Mu_toe = 234.615 kN*m/m

- stem As solve: A=-2.667, B=238170.000, C=-280000000.000, disc=53738282233.333, As=88122.223 mm^2/m
- heel As solve: A=-2.667, B=306170.000, C=-1625000000.000, disc=76406735566.667, As=109235.191 mm^2/m
- toe As solve: A=-2.667, B=306170.000, C=-234615384.615, disc=91237504797.436, As=114042.275 mm^2/m

## Criteria checks
- Sliding (>= 1.500): PASS
- Overturning (>= 2.000): PASS
- Bearing (qmax <= 30000.000 kPa): PASS
- No-tension (|e|<=B/6 and qmin>=0): PASS

## Summary
- FS_sliding = 3.921
- FS_overturning = 14.095
- qmax = 81.805 kPa
- qmin = 152.811 kPa
- As_stem = 88122.223 mm^2/m
- As_heel = 109235.191 mm^2/m
- As_toe = 114042.275 mm^2/m