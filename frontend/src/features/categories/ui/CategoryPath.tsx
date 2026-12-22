import { Flex, Typography } from "antd";

interface CategoryPathProps {
  path: readonly string[];
  strong?: boolean;
}

export function CategoryPath({ path, strong = true }: CategoryPathProps) {
  const hasAncestors = path.length > 1;
  return (
    <Flex title={path.join(" / ")} align="center" gap={4} style={{ flex: 1, minWidth: 0 }}>
      {hasAncestors && (
        <>
          <Typography.Text type="secondary" ellipsis>
            {path.slice(0, -1).join(" / ")}
          </Typography.Text>
          <Typography.Text type="secondary"> / </Typography.Text>
        </>
      )}
      <Typography.Text
        strong={strong}
        ellipsis
        style={hasAncestors ? { flexShrink: 0, maxWidth: "65%" } : undefined}
      >
        {path.at(-1)}
      </Typography.Text>
    </Flex>
  );
}
