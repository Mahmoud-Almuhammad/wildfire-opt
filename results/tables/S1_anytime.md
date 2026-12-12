# S1_anytime: median HV and ranking at 10k / 25k / 50k evaluations

- exploratory (no tests); source: archive snapshots in results/runs/phase6
- random search descriptive

| label | instance | sub_region | level | evaluations | hv_ga | hv_pso | hv_nsga2 | hv_random_search | ranking_main | ranking_with_random |
|---|---|---|---|---|---|---|---|---|---|---|
| exploratory | R1_low | R1 | low | 10000 | 1.283 | 1.243 | 1.3 | 1.114 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R1_low | R1 | low | 25000 | 1.292 | 1.255 | 1.3 | 1.139 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R1_low | R1 | low | 50000 | 1.294 | 1.263 | 1.3 | 1.147 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R1_base | R1 | base | 10000 | 1.355 | 1.32 | 1.385 | 1.164 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R1_base | R1 | base | 25000 | 1.38 | 1.331 | 1.406 | 1.189 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R1_base | R1 | base | 50000 | 1.383 | 1.332 | 1.407 | 1.21 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R1_high | R1 | high | 10000 | 1.219 | 1.186 | 1.238 | 1.029 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R1_high | R1 | high | 25000 | 1.246 | 1.202 | 1.271 | 1.065 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R1_high | R1 | high | 50000 | 1.247 | 1.203 | 1.272 | 1.082 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R2_low | R2 | low | 10000 | 1.315 | 1.301 | 1.326 | 1.22 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R2_low | R2 | low | 25000 | 1.33 | 1.306 | 1.353 | 1.233 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R2_low | R2 | low | 50000 | 1.332 | 1.309 | 1.354 | 1.241 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R2_base | R2 | base | 10000 | 1.26 | 1.239 | 1.283 | 1.144 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R2_base | R2 | base | 25000 | 1.286 | 1.249 | 1.305 | 1.164 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R2_base | R2 | base | 50000 | 1.287 | 1.25 | 1.308 | 1.174 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R2_high | R2 | high | 10000 | 1.251 | 1.218 | 1.267 | 1.113 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R2_high | R2 | high | 25000 | 1.283 | 1.226 | 1.298 | 1.126 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R2_high | R2 | high | 50000 | 1.284 | 1.227 | 1.298 | 1.138 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R3_low | R3 | low | 10000 | 1.214 | 1.207 | 1.227 | 1.151 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R3_low | R3 | low | 25000 | 1.225 | 1.212 | 1.232 | 1.159 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R3_low | R3 | low | 50000 | 1.225 | 1.213 | 1.232 | 1.167 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R3_base | R3 | base | 10000 | 1.193 | 1.182 | 1.2 | 1.129 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R3_base | R3 | base | 25000 | 1.205 | 1.185 | 1.215 | 1.141 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R3_base | R3 | base | 50000 | 1.206 | 1.187 | 1.216 | 1.144 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R3_high | R3 | high | 10000 | 1.199 | 1.187 | 1.207 | 1.125 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R3_high | R3 | high | 25000 | 1.217 | 1.192 | 1.226 | 1.135 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R3_high | R3 | high | 50000 | 1.218 | 1.194 | 1.227 | 1.141 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R4_low | R4 | low | 10000 | 1.32 | 1.286 | 1.345 | 1.155 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R4_low | R4 | low | 25000 | 1.34 | 1.292 | 1.355 | 1.177 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R4_low | R4 | low | 50000 | 1.341 | 1.294 | 1.357 | 1.185 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R4_base | R4 | base | 10000 | 1.214 | 1.177 | 1.226 | 1.07 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R4_base | R4 | base | 25000 | 1.238 | 1.195 | 1.253 | 1.08 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R4_base | R4 | base | 50000 | 1.24 | 1.196 | 1.254 | 1.092 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R4_high | R4 | high | 10000 | 1.213 | 1.18 | 1.238 | 1.042 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R4_high | R4 | high | 25000 | 1.241 | 1.19 | 1.262 | 1.061 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
| exploratory | R4_high | R4 | high | 50000 | 1.243 | 1.19 | 1.263 | 1.067 | nsga2 > ga > pso | nsga2 > ga > pso > random_search |
