// scaling.cpp
// multicore scalability on the EPYC 7V13 (Zen 3)
// prints CSV: workload,threads,pin,rep,seconds,work_units,throughput
// build: g++ -O2 -std=c++17 -pthread -march=native -o scaling scaling.cpp

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

#include <pthread.h>
#include <sched.h>

// total work for each workload (split across threads)
const uint64_t COMPUTE_ITERS = 8000000000ULL;  
const size_t   MEM_MB        = 2048;           
const int      MEM_PASSES    = 5;
const uint64_t COUNTER_ITERS = 1000000000ULL;
const int      WARMUP        = 1;              

//topology

static std::string readLine(const std::string& path) {
    std::ifstream f(path);
    std::string s;
    if (f) std::getline(f, s);
    return s;
}


static std::vector<int> parseCpuList(const std::string& s) {
    std::vector<int> cpus;
    std::stringstream ss(s);
    std::string part;
    while (std::getline(ss, part, ',')) {
        if (part.empty()) continue;
        size_t dash = part.find('-');
        if (dash == std::string::npos) {
            cpus.push_back(std::stoi(part));
        } else {
            int lo = std::stoi(part.substr(0, dash));
            int hi = std::stoi(part.substr(dash + 1));
            for (int c = lo; c <= hi; c++) cpus.push_back(c);
        }
    }
    std::sort(cpus.begin(), cpus.end());
    return cpus;
}

struct Topology {
    std::vector<std::vector<int>> l3Groups;  // physical cores grouped by shared L3
    std::vector<int> smtSiblings;            // the 2nd hw thread of each core
};

static Topology readTopology() {
    Topology topo;

    // only use cpus we're actually allowed to run 
    cpu_set_t mask;
    CPU_ZERO(&mask);
    sched_getaffinity(0, sizeof(mask), &mask);
    std::set<int> allowed;
    for (int c = 0; c < CPU_SETSIZE; c++)
        if (CPU_ISSET(c, &mask)) allowed.insert(c);

    std::map<std::string, int> groupIndex;  

    for (int cpu : allowed) {
        std::string dir = "/sys/devices/system/cpu/cpu" + std::to_string(cpu);

        
        std::vector<int> sibs = parseCpuList(readLine(dir + "/topology/thread_siblings_list"));
        int primary = cpu;
        for (int s : sibs) {
            if (allowed.count(s)) { primary = s; break; }
        }
        if (primary != cpu) {
            topo.smtSiblings.push_back(cpu);
            continue;
        }

        std::string l3 = readLine(dir + "/cache/index3/shared_cpu_list");
        if (l3.empty()) l3 = "unknown";
        if (!groupIndex.count(l3)) {
            groupIndex[l3] = topo.l3Groups.size();
            topo.l3Groups.push_back({});
        }
        topo.l3Groups[groupIndex[l3]].push_back(cpu);
    }
    return topo;
}


static std::vector<int> pinOrder(const Topology& topo, const std::string& pin) {
    std::vector<int> order;
    if (pin == "close") {
        for (const auto& g : topo.l3Groups)
            order.insert(order.end(), g.begin(), g.end());
    } else if (pin == "spread") {
        size_t longest = 0;
        for (const auto& g : topo.l3Groups) longest = std::max(longest, g.size());
        for (size_t i = 0; i < longest; i++)
            for (const auto& g : topo.l3Groups)
                if (i < g.size()) order.push_back(g[i]);
    }
    order.insert(order.end(), topo.smtSiblings.begin(), topo.smtSiblings.end());
    return order;
}

static void pinThread(int cpu) {
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(cpu, &set);
    pthread_setaffinity_np(pthread_self(), sizeof(set), &set);
}

static void printTopology(const Topology& topo) {
    printf("L3 groups: %zu\n", topo.l3Groups.size());
    for (size_t i = 0; i < topo.l3Groups.size(); i++) {
        printf("  L3 %zu (%zu cores):", i, topo.l3Groups[i].size());
        for (int c : topo.l3Groups[i]) printf(" %d", c);
        printf("\n");
    }
    printf("SMT siblings: %zu\n", topo.smtSiblings.size());
}

//workloads

// 8 independent chains so the core isn't stuck waiting on one result.
// everything stays in registers -> threads share basically nothing
static double computeWork(uint64_t iters, double seed) {
    double a0 = seed, a1 = seed + 1, a2 = seed + 2, a3 = seed + 3;
    double a4 = seed + 4, a5 = seed + 5, a6 = seed + 6, a7 = seed + 7;
    const double m = 0.9999999, b = 1e-7;  // keeps values from blowing up
    for (uint64_t i = 0; i < iters; i++) {
        a0 = a0 * m + b; a1 = a1 * m + b; a2 = a2 * m + b; a3 = a3 * m + b;
        a4 = a4 * m + b; a5 = a5 * m + b; a6 = a6 * m + b; a7 = a7 * m + b;
    }
    return a0 + a1 + a2 + a3 + a4 + a5 + a6 + a7;
}

// one add per 8 bytes, so RAM is the bottleneck not the math
static double memoryWork(const uint64_t* data, size_t n, int passes) {
    uint64_t sum = 0;
    for (int p = 0; p < passes; p++)
        for (size_t i = 0; i < n; i++) sum += data[i];
    return (double)sum;
}

// volatile = real load + store to memory every time.
// falseshare and padded both call this, only the counter spacing changes
static double counterWork(volatile uint64_t* counter, uint64_t iters) {
    for (uint64_t i = 0; i < iters; i++) *counter = *counter + 1;
    return (double)*counter;
}

//args

struct Args {
    std::string workload = "compute";
    std::string pin = "none";
    int threads = 1;
    int reps = 5;
    bool header = false;
    bool topology = false;
};

static void usage() {
    fprintf(stderr,
        "usage: scaling --workload {compute|memory|falseshare|padded} --threads N\n"
        "               [--pin none|close|spread] [--reps R] [--header]\n"
        "       scaling --topology\n");
    exit(1);
}

static Args parseArgs(int argc, char** argv) {
    Args a;
    for (int i = 1; i < argc; i++) {
        std::string k = argv[i];
        if (k == "--header")   { a.header = true; continue; }
        if (k == "--topology") { a.topology = true; continue; }
        if (i + 1 >= argc) usage();
        std::string v = argv[++i];
        if (k == "--workload")     a.workload = v;
        else if (k == "--threads") a.threads = std::stoi(v);
        else if (k == "--pin")     a.pin = v;
        else if (k == "--reps")    a.reps = std::stoi(v);
        else usage();
    }
    bool okWork = a.workload == "compute" || a.workload == "memory" ||
                  a.workload == "falseshare" || a.workload == "padded";
    bool okPin = a.pin == "none" || a.pin == "close" || a.pin == "spread";
    if (!okWork || !okPin || a.threads < 1 || a.reps < 1) usage();
    return a;
}


static volatile double sink;

//main

int main(int argc, char** argv) {
    Args a = parseArgs(argc, argv);
    Topology topo = readTopology();

    if (a.topology) {
        printTopology(topo);
        return 0;
    }

    const int N = a.threads;
    std::vector<int> cpus;
    if (a.pin != "none") {
        cpus = pinOrder(topo, a.pin);
        if (N > (int)cpus.size()) {
            fprintf(stderr, "only %zu cpus available, asked for %d threads\n", cpus.size(), N);
            return 1;
        }
    }

    // 2GB array for the memory test
    const size_t memElems = MEM_MB * 1024 * 1024 / sizeof(uint64_t);
    uint64_t* mem = nullptr;
    if (a.workload == "memory") {
        mem = (uint64_t*)malloc(memElems * sizeof(uint64_t));
        if (!mem) { fprintf(stderr, "malloc failed\n"); return 1; }
    }

    
    const size_t stride = (a.workload == "padded") ? 8 : 1;
    const size_t counterBytes = (N * stride * sizeof(uint64_t) / 64 + 1) * 64;
    uint64_t* counters = (uint64_t*)aligned_alloc(64, counterBytes);
    if (!counters) { fprintf(stderr, "alloc failed\n"); return 1; }

    if (a.header)
        printf("workload,threads,pin,rep,seconds,work_units,throughput\n");

    std::vector<double> results(N);

    
    for (int rep = -WARMUP; rep < a.reps; rep++) {
        memset(counters, 0, counterBytes);
        std::atomic<int> ready{0};
        std::atomic<bool> go{false};
        std::vector<std::thread> pool;

        for (int t = 0; t < N; t++) {
            pool.emplace_back([&, t]() {
                if (a.pin != "none") pinThread(cpus[t]);

                // this thread's slice of the array
                size_t lo = memElems * t / N;
                size_t hi = memElems * (t + 1) / N;

                
                if (mem)
                    for (size_t i = lo; i < hi; i++) mem[i] = i;

                ready++;
                while (!go) { }  // wait 

                if (a.workload == "compute")
                    results[t] = computeWork(COMPUTE_ITERS / N, 1.0 + t);
                else if (a.workload == "memory")
                    results[t] = memoryWork(mem + lo, hi - lo, MEM_PASSES);
                else
                    results[t] = counterWork(counters + t * stride, COUNTER_ITERS / N);
            });
        }

        while (ready < N) { }
        auto start = std::chrono::steady_clock::now();
        go = true;
        for (auto& th : pool) th.join();
        auto end = std::chrono::steady_clock::now();
        double secs = std::chrono::duration<double>(end - start).count();

        double total = 0;
        for (double r : results) total += r;
        sink = total;

        if (rep < 0) continue;

        double units;
        if (a.workload == "compute")
            units = (double)(COMPUTE_ITERS / N) * N * 8;
        else if (a.workload == "memory")
            units = (double)memElems * sizeof(uint64_t) * MEM_PASSES;
        else
            units = (double)(COUNTER_ITERS / N) * N;

        printf("%s,%d,%s,%d,%.6f,%.0f,%.6e\n", a.workload.c_str(), N,
               a.pin.c_str(), rep, secs, units, units / secs);
        fflush(stdout);
    }

    free(mem);
    free(counters);
    return 0;
}
