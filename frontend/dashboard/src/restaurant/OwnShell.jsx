import Shell from "../components/Shell.jsx";
import { RESTAURANT_NAV } from "./nav.js";
import { useRestaurant } from "./useRestaurant.js";

/** The page frame with the signed-in restaurant's name. */
export default function OwnShell({ children }) {
  const { restaurant } = useRestaurant();
  return <Shell title={restaurant?.name ?? "Restaurant"} nav={RESTAURANT_NAV}>{children}</Shell>;
}
