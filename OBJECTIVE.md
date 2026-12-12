# Objective

## Purpose

Help people understand their Eero networks by asking an AI assistant questions in plain language, without giving the assistant their Eero credentials or control over the network.

## Problem and audience

People who manage their own Eero networks often need to piece together several observations to troubleshoot a connection. An MCP-compatible assistant should be able to answer questions like “Is the network offline, or is it just my laptop?” using information from Eero.

## Desired outcomes

- Owners can check network health, connectivity and connected devices in conversation.
- Owners can tell what the available information supports. For example, an assistant can distinguish an offline network from a failed status check.
- Owners can install, operate and maintain the service themselves.

## Direction

Expand coverage based on the questions owners ask. Keep access read-only unless a future change in direction receives explicit approval.

## Scope and non-goals

The service complements the Eero app. It does not replace the app, change settings, trigger network actions or give agents arbitrary access to the Eero API.

## Guiding principles

- Keep Eero sign-in and credentials under the owner’s control.
- Share only the information needed to answer the question.
- Prefer simple tools that solve common problems over adding functionality for its own sake.
