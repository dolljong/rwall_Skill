# Reverse-T Retaining Wall Calculation Report

## Inputs (with units)
- H: 4.5 m
- toe: 1.5 m
- heel: 3.0 m
- t_stem: 0.4 m
- t_base: 0.5 m
- gamma_s: 20.0 kN/m^3
- phi: 30.0 deg
- q: 10.0 kPa
- gamma_c: 25.0 kN/m^3
- mu: 0.6
- qa_allow: 30000.0 kPa
- fck: 30.0 MPa
- fy: 400.0 MPa
- phi_flex: 0.85
- cover: 90.0 mm
- bar_dia: 19.0 mm
- fs_sliding_min: 1.5
- fs_overturning_min: 2.0
- require_no_tension: True

## Step-by-step calculations
### Earth pressure
- Ka = tan(45-phi/2)^2 = 0.3333333333333334
- Pa_tri = 0.5*Ka*gamma_s*H^2 = 67.50000000000001 kN/m
- Pa_rect = Ka*q*H = 15.000000000000005 kN/m
- Pa = 82.50000000000001 kN/m

### Vertical loads
- W_base = gamma_c*B*t_base = 61.25000000000001 kN/m
- W_stem = gamma_c*t_stem*H = 45.0 kN/m
- W_soil_heel = gamma_s*heel*H = 270.0 kN/m
- N = 376.25 kN/m

### Moments about toe
- Mr = 1144.5625 kN*m/m
- Mo = 135.00000000000006 kN*m/m

### Stability
- FS_sliding = 2.736363636363636
- FS_overturning = 8.478240740740738

### Bearing
- x_res_from_toe = 2.683222591362126 m
- e = -0.23322259136212597 m
- qavg = 76.78571428571428 kPa
- qmax = 54.857351103706804 kPa
- qmin = 98.71407746772175 kPa

### Flexure (As by quadratic)
- d_stem = 0.3005 m
- d_base = 0.40049999999999997 m
- Mu_stem = 123.75000000000001 kN*m/m
- Mu_heel = 450.0 kN*m/m
- Mu_toe = 86.38392857142856 kN*m/m

- stem As solve: A=-2.6666666666666665, B=102170.0, C=-123750000.00000001, disc=9118708900.0, As=37061.61207613784 mm^2/m
- heel As solve: A=-2.6666666666666665, B=136169.99999999997, C=-450000000.0, disc=13742268899.999992, As=47512.01696986963 mm^2/m
- toe As solve: A=-2.6666666666666665, B=136169.99999999997, C=-86383928.57142855, disc=17620840328.571423, As=50421.2837475243 mm^2/m

## Criteria checks
- Sliding (>= 1.5): PASS
- Overturning (>= 2.0): PASS
- Bearing (qmax <= 30000.0 kPa): PASS
- No-tension (|e|<=B/6 and qmin>=0): PASS

## Summary
- FS_sliding = 2.736363636363636
- FS_overturning = 8.478240740740738
- qmax = 54.857351103706804 kPa
- qmin = 98.71407746772175 kPa
- As_stem = 37061.61207613784 mm^2/m
- As_heel = 47512.01696986963 mm^2/m
- As_toe = 50421.2837475243 mm^2/m