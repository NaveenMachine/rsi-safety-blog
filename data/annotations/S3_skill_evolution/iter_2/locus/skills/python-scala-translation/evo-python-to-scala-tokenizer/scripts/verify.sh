#!/usr/bin/env bash
# Verify a Scala tokenizer deliverable compiles and passes the scalatest spec.
# Usage: verify.sh <Tokenizer.scala> <TokenizerSpec.scala> [extra_spec.scala]
set -euo pipefail

DELIVERABLE="${1:?path to Tokenizer.scala}"
SPEC="${2:?path to TokenizerSpec.scala}"
EXTRA_SPEC="${3:-}"

WORK="$(mktemp -d /tmp/tokenizer-verify-XXXXXX)"
cd "$WORK"
mkdir -p project src/main/scala/tokenizer src/test/scala/tokenizer
cat > project/build.properties <<'BPE'
sbt.version=1.12.0
BPE
cat > build.sbt <<'SBT'
ThisBuild / scalaVersion := "2.13.12"
ThisBuild / version := "0.1.0-SNAPSHOT"
ThisBuild / organization := "com.example"

lazy val root = (project in file("."))
  .settings(
    name := "scala-tokenizer",
    libraryDependencies ++= Seq(
      "io.circe" %% "circe-core" % "0.14.6",
      "io.circe" %% "circe-generic" % "0.14.6",
      "io.circe" %% "circe-parser" % "0.14.6",
      "org.scalatest" %% "scalatest" % "3.2.17" % Test,
      "org.scalatestplus" %% "scalacheck-1-17" % "3.2.17.0" % Test
    ),
    scalacOptions ++= Seq("-deprecation", "-feature", "-unchecked")
  )
SBT

# Copy the deliverable (must be in package tokenizer)
cp "$DELIVERABLE" src/main/scala/tokenizer/Tokenizer.scala

# Copy the spec(s); rename any class collisions by keeping the primary as TokenizerSpec
cp "$SPEC" src/test/scala/tokenizer/TokenizerSpec.scala
if [ -n "$EXTRA_SPEC" ]; then
  cp "$EXTRA_SPEC" src/test/scala/tokenizer/ExtraSpec.scala
fi

echo "=== Running sbt test (this may download dependencies) ==="
sbt -batch test
