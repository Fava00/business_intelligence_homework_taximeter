select test_start as teszt_kezdete, test_end as teszt_vege,
       trained_through as tanitas_utolso_napja,
       evaluated_rows as ertekelt_zona_szolgaltatas_orak,
       round(baseline_mae::numeric, 3) as baseline_mae,
       round(model_mae::numeric, 3) as modell_mae
from forecast.evaluation
