# LLM Evaluation and Reliability Framework

**Status: Planned.** This repository currently contains only the project introduction.

## Overview

A new retrieval strategy might produce faster answers while dropping the source passages that support them. Average latency alone would miss that regression.

## Proposed scope

The framework would run the same questions against a baseline and a candidate version, then compare citation support, accuracy, latency, and cost. Reviewers could inspect individual failures before a release.
