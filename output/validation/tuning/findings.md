# Window and timeout tuning

Tested 80 configurations: GBN and SR, N in {2,4,8,16,32}, TIMEOUT in {5,10,15,20,21,25,30,40}. Each configuration used all five grading channels, five seeds for default-workload correctness/overhead, and three seeds for gaming correctness/lateness: 3,200 simulations. No configuration passed both an overhead limit of 3 and a gaming late fraction limit of 0.05 across all channels. Every simulated run delivered correctly.

With N=8 and TIMEOUT=5, both protocols pass all gaming lateness scenarios. The worst mean late share is 0.3333% for GBN and 0.0% for SR. Their worst default-workload overhead is respectively 8.114 and 6.212, failing the overhead limit. The exact CLI checks are saved alongside this file.

The lowest worst-channel overhead in the tested grid was GBN 3.09 (N=2, TIMEOUT=30) and SR 3.18 (N=32, TIMEOUT=40), both still over 3. This finite search does not prove that every possible protocol enhancement or parameter setting is infeasible.

The shipped defaults and protocols were not changed. Timeouts below the 20-unit RTT trigger retries before valid ACKs can return. Faster recovery improves deadlines but consumes more data transmissions. Passing delivery correctness does not guarantee meeting arbitrary performance limits. Performance limits in grade.py are optional policies, rather than requirements that every correct textbook implementation automatically meets.
