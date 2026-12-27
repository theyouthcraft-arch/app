import Lean.Data.Json
import YouthCraft.Json

open Lean YouthCraft

def main : IO UInt32 := do
  let stdin ← IO.getStdin
  let input ← stdin.readToEnd
  let parsed := Json.parse input >>= handleRequest
  match parsed with
  | .ok out =>
    IO.println out.compress
    return 0
  | .error err =>
    IO.println (Json.mkObj [("error", .str err)]).compress
    return 1
