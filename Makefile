CC = clang
CFLAGS = -O2 -Wall

all: bin bin/cpu_bench bin/io_bench bin/loadgen

bin:
	mkdir -p bin

bin/cpu_bench: src/cpu_bench.c
	$(CC) $(CFLAGS) -o bin/cpu_bench src/cpu_bench.c

bin/io_bench: src/io_bench.c
	$(CC) $(CFLAGS) -o bin/io_bench src/io_bench.c

bin/loadgen: src/loadgen.c
	$(CC) $(CFLAGS) -o bin/loadgen src/loadgen.c

clean:
	rm -f bin/cpu_bench bin/io_bench bin/loadgen

.PHONY: all clean
