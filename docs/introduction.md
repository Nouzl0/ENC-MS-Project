(introduction)=
# Introduction

Road traffic is the main source of noise in Brno. Noise at night disturbs sleep and harms health, so
Czech law sets limits for road noise at the facades of homes {cite:p}`nv272`. The city publishes an
official noise map {cite:p}`brnodata`, but it has three gaps. It gives one long-term average per
place, in steps of 5 dB. It is renewed only every five years. And it cannot answer "what if"
questions, such as how much a lower speed limit would help.

The goal of this paper is to find out **when and where** road noise in Brno exceeds the legal limit,
and **which measures** would bring it back under. It answers four questions:

1. Which streets exceed the limit, and in which hours is it worst?
2. How certain is each answer, given that the inputs are estimates?
3. How much would a lower speed, fewer trucks or a quieter road surface help?
4. Do the estimates agree with the official noise map?

To answer them, the project builds a **digital twin**: a computer model of the city's main streets
that keeps their data and their simulated state together. It covers 3,084 road segments: the pieces
of street in the city's traffic data that carry at least 3,000 vehicles per day. The results are
estimates, not measurements. They show where the limit is probably exceeded and where it would be
worth measuring.
