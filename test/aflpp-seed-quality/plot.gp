# usage: gnuplot -e "target='json'; nautilus='out/json/nautilus/afl.csv'; grammarinator='out/json/grammarinator/afl.csv'; output='out/json/edges.png'; output_time='out/json/edges-time.png'" plot.gp
set terminal pngcairo size 1000,500
set output output
set datafile separator ','
set key left top
set grid
set xlabel 'executions'
set ylabel 'edges covered (AFL++)'
set title target.' edge coverage of plain AFL++, by seed set'
plot nautilus       using 1:2 skip 1 with lines lw 2 title 'AFL++, Nautilus seeds', \
     grammarinator  using 1:2 skip 1 with lines lw 2 title 'AFL++, Grammarinator seeds'

set output output_time
set xlabel 'seconds'
set title target.' edge coverage of plain AFL++ over time, by seed set'
plot nautilus       using 3:2 skip 1 with lines lw 2 title 'AFL++, Nautilus seeds', \
     grammarinator  using 3:2 skip 1 with lines lw 2 title 'AFL++, Grammarinator seeds'
