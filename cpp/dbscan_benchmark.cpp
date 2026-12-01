// C++11 DBSCAN benchmark for POI coordinates.
// This is an optional experiment; Python remains the production pipeline.

#include <chrono>
#include <algorithm>
#include <cstdint>
#include <cmath>
#include <fstream>
#include <iostream>
#include <queue>
#include <stdexcept>
#include <sstream>
#include <string>
#include <unordered_map>
#include <vector>

struct Point {
    double x;
    double y;
};

struct Cell {
    int x;
    int y;
    bool operator==(const Cell& other) const { return x == other.x && y == other.y; }
};

struct CellHash {
    std::size_t operator()(const Cell& cell) const {
        const auto x = static_cast<std::uint64_t>(static_cast<std::int64_t>(cell.x));
        const auto y = static_cast<std::uint64_t>(static_cast<std::int64_t>(cell.y));
        return static_cast<std::size_t>((x * 73856093ULL) ^ (y * 19349663ULL));
    }
};

std::vector<std::string> parse_csv_line(const std::string& line) {
    std::vector<std::string> fields;
    std::string field;
    bool quoted = false;
    for (std::size_t i = 0; i < line.size(); ++i) {
        const char current = line[i];
        if (current == '"') {
            if (quoted && i + 1 < line.size() && line[i + 1] == '"') {
                field += '"';
                ++i;
            } else {
                quoted = !quoted;
            }
        } else if (current == ',' && !quoted) {
            fields.push_back(field);
            field.clear();
        } else {
            field += current;
        }
    }
    fields.push_back(field);
    return fields;
}

int find_column(const std::vector<std::string>& header, const std::string& name) {
    for (std::size_t i = 0; i < header.size(); ++i) {
        if (header[i] == name) {
            return static_cast<int>(i);
        }
    }
    return -1;
}

std::vector<Point> load_points(const std::string& filename) {
    std::ifstream input(filename);
    if (!input) {
        throw std::runtime_error("cannot open input CSV: " + filename);
    }

    std::string line;
    if (!std::getline(input, line)) {
        throw std::runtime_error("input CSV is empty");
    }
    const auto header = parse_csv_line(line);
    const int lon_index = find_column(header, "lon");
    const int lat_index = find_column(header, "lat");
    if (lon_index < 0 || lat_index < 0) {
        throw std::runtime_error("CSV must contain lon and lat columns");
    }

    std::vector<Point> points;
    constexpr double reference_lat = 40.0;
    constexpr double pi = 3.14159265358979323846;
    constexpr double meters_per_degree = 111320.0;
    const double longitude_scale = meters_per_degree * std::cos(reference_lat * pi / 180.0);
    while (std::getline(input, line)) {
        const auto fields = parse_csv_line(line);
        if (static_cast<int>(fields.size()) <= std::max(lon_index, lat_index)) {
            continue;
        }
        try {
            const double lon = std::stod(fields[lon_index]);
            const double lat = std::stod(fields[lat_index]);
            points.push_back({lon * longitude_scale, lat * meters_per_degree});
        } catch (const std::exception&) {
            // Skip malformed rows rather than silently changing valid points.
        }
    }
    return points;
}

int cell_coordinate(double value, double cell_size) {
    return static_cast<int>(std::floor(value / cell_size));
}

int main(int argc, char** argv) {
    if (argc < 2 || argc > 4) {
        std::cerr << "Usage: dbscan_benchmark.exe <csv> [eps_m] [min_samples]\n";
        return 2;
    }

    const std::string filename = argv[1];
    const double eps = argc >= 3 ? std::stod(argv[2]) : 300.0;
    const int min_samples = argc >= 4 ? std::stoi(argv[3]) : 25;
    if (eps <= 0 || min_samples < 1) {
        std::cerr << "eps_m must be positive and min_samples must be >= 1\n";
        return 2;
    }

    try {
        const auto started_at = std::chrono::steady_clock::now();
        const auto points = load_points(filename);
        const double eps_squared = eps * eps;
        std::unordered_map<Cell, std::vector<int>, CellHash> grid;
        for (std::size_t i = 0; i < points.size(); ++i) {
            const Cell cell{cell_coordinate(points[i].x, eps), cell_coordinate(points[i].y, eps)};
            grid[cell].push_back(static_cast<int>(i));
        }

        std::vector<int> labels(points.size(), -2);
        int cluster_count = 0;
        int largest_cluster = 0;
        for (std::size_t seed = 0; seed < points.size(); ++seed) {
            if (labels[seed] != -2) {
                continue;
            }
            const Cell seed_cell{cell_coordinate(points[seed].x, eps), cell_coordinate(points[seed].y, eps)};
            std::vector<int> neighbors;
            for (int dx = -1; dx <= 1; ++dx) {
                for (int dy = -1; dy <= 1; ++dy) {
                    const auto found = grid.find({seed_cell.x + dx, seed_cell.y + dy});
                    if (found == grid.end()) continue;
                    for (const int candidate : found->second) {
                        const double ddx = points[seed].x - points[candidate].x;
                        const double ddy = points[seed].y - points[candidate].y;
                        if (ddx * ddx + ddy * ddy <= eps_squared) neighbors.push_back(candidate);
                    }
                }
            }
            if (static_cast<int>(neighbors.size()) < min_samples) {
                labels[seed] = -1;
                continue;
            }

            const int cluster_id = cluster_count++;
            labels[seed] = cluster_id;
            std::queue<int> expansion;
            for (const int neighbor : neighbors) expansion.push(neighbor);
            int cluster_size = 1;
            while (!expansion.empty()) {
                const int current = expansion.front();
                expansion.pop();
                if (labels[current] == -1) labels[current] = cluster_id;
                if (labels[current] != -2) continue;
                labels[current] = cluster_id;
                ++cluster_size;

                const Cell current_cell{cell_coordinate(points[current].x, eps), cell_coordinate(points[current].y, eps)};
                std::vector<int> current_neighbors;
                for (int dx = -1; dx <= 1; ++dx) {
                    for (int dy = -1; dy <= 1; ++dy) {
                        const auto found = grid.find({current_cell.x + dx, current_cell.y + dy});
                        if (found == grid.end()) continue;
                        for (const int candidate : found->second) {
                            const double ddx = points[current].x - points[candidate].x;
                            const double ddy = points[current].y - points[candidate].y;
                            if (ddx * ddx + ddy * ddy <= eps_squared) current_neighbors.push_back(candidate);
                        }
                    }
                }
                if (static_cast<int>(current_neighbors.size()) >= min_samples) {
                    for (const int candidate : current_neighbors) {
                        if (labels[candidate] <= -1) expansion.push(candidate);
                    }
                }
            }
            largest_cluster = std::max(largest_cluster, cluster_size);
        }

        int noise = 0;
        for (const int label : labels) if (label == -1 || label == -2) ++noise;
        const auto elapsed = std::chrono::duration<double>(std::chrono::steady_clock::now() - started_at).count();
        std::cout << "points=" << points.size() << "\n"
                  << "eps_m=" << eps << "\n"
                  << "min_samples=" << min_samples << "\n"
                  << "n_clusters=" << cluster_count << "\n"
                  << "n_noise=" << noise << "\n"
                  << "noise_rate=" << (points.empty() ? 0.0 : noise * 100.0 / points.size()) << "\n"
                  << "largest_cluster=" << largest_cluster << "\n"
                  << "largest_share=" << (points.empty() ? 0.0 : largest_cluster * 100.0 / points.size()) << "\n"
                  << "elapsed_seconds=" << elapsed << "\n";
    return 0;
    } catch (const std::exception& error) {
        std::cerr << "ERROR: " << error.what() << "\n";
        return 1;
    }
}
